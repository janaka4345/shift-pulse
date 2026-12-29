"""Write handlers owned by the timesheets slice (Shift approval & Exception resolution)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.celery_app import enqueue_operational_task
from shiftpulse_api.shared.audit import record_audit_log
from shiftpulse_api.shared.events import build_ops_event, schedule_ops_event_after_commit
from shiftpulse_api.shared.problems import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableEntityError,
)
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.attendance.domain import SyncStatus
from shiftpulse_api.slices.attendance.models import AttendanceEvent
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    is_work_site_in_scope,
)
from shiftpulse_api.slices.identity.models import User
from shiftpulse_api.slices.identity.queries import get_user_scope_grants
from shiftpulse_api.slices.shifts.domain import (
    ShiftStatus,
    ShiftTransitionError,
    ShiftVersionConflictError,
    check_optimistic_version,
    validate_shift_transition,
)
from shiftpulse_api.slices.shifts.models import Shift
from shiftpulse_api.slices.timesheets.domain import (
    TimesheetDomainError,
    TimesheetStatus,
    TimesheetVersionConflictError,
    calculate_timesheet_pay,
    check_timesheet_version,
)
from shiftpulse_api.slices.timesheets.models import Timesheet


@dataclass(frozen=True, slots=True)
class ShiftApprovalResult:
    """Result of approving a COMPLETED Shift or resolving an EXCEPTION_REVIEW Shift."""

    shift: Shift
    timesheet: Timesheet


def _dispatch_celery_task(task_name: str, queue: str, kwargs: dict[str, object]) -> None:
    enqueue_operational_task(task_name, queue=queue, kwargs=kwargs)


async def _load_scoped_locked_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    expected_shift_version: int,
    redis_client: aioredis.Redis | None,
) -> Shift:
    shift = await session.scalar(select(Shift).where(Shift.id == shift_id).with_for_update())
    if shift is None:
        raise NotFoundError(detail=f"Shift '{shift_id}' not found.")

    if actor.role is Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=actor.org_id,
            user_id=actor.user_id,
            redis_client=redis_client,
        )
        if not is_work_site_in_scope(grants, shift.client_tenant_id, shift.work_site_id):
            raise ForbiddenError(detail="Work Site is outside your granted scope.")

    try:
        check_optimistic_version(
            current_version=shift.version, expected_version=expected_shift_version
        )
    except ShiftVersionConflictError as exc:
        raise ConflictError(detail=str(exc)) from exc

    return shift


async def _upsert_approved_timesheet(
    session: AsyncSession,
    *,
    actor: Principal,
    shift: Shift,
    worker_id: uuid.UUID,
    check_in_at: datetime | None,
    check_out_at: datetime | None,
    unpaid_break_minutes: int | None,
    resolution_note: str | None,
    expected_timesheet_version: int | None,
    now: datetime,
) -> Timesheet:
    timesheet = await session.scalar(
        select(Timesheet)
        .where(Timesheet.shift_id == shift.id, Timesheet.worker_id == worker_id)
        .with_for_update()
    )

    if timesheet is not None:
        if expected_timesheet_version is not None:
            try:
                check_timesheet_version(
                    current_version=timesheet.version,
                    expected_version=expected_timesheet_version,
                )
            except TimesheetVersionConflictError as exc:
                raise ConflictError(detail=str(exc)) from exc

        eff_in = check_in_at if check_in_at is not None else timesheet.check_in_at
        eff_out = check_out_at if check_out_at is not None else timesheet.check_out_at
        eff_break = (
            unpaid_break_minutes
            if unpaid_break_minutes is not None
            else timesheet.unpaid_break_minutes
        )
        try:
            calc = calculate_timesheet_pay(
                scheduled_start=shift.starts_at,
                scheduled_end=shift.ends_at,
                actual_check_in=eff_in,
                actual_check_out=eff_out,
                pay_rate_cents=shift.pay_rate_cents,
                unpaid_break_minutes=eff_break,
            )
        except TimesheetDomainError as exc:
            raise UnprocessableEntityError(detail=str(exc)) from exc

        timesheet.check_in_at = eff_in
        timesheet.check_out_at = eff_out
        timesheet.unpaid_break_minutes = eff_break
        timesheet.scheduled_minutes = calc.scheduled_minutes
        timesheet.worked_minutes = calc.worked_minutes
        timesheet.payable_minutes = calc.payable_minutes
        timesheet.payable_hours = calc.payable_hours
        timesheet.pay_rate_cents = shift.pay_rate_cents
        timesheet.gross_pay_cents = calc.gross_pay_cents
        timesheet.status = TimesheetStatus.APPROVED
        if resolution_note is not None:
            timesheet.resolution_note = resolution_note
        timesheet.approved_by_user_id = actor.user_id
        timesheet.approved_at = now
        timesheet.version += 1
        timesheet.updated_at = now
        return timesheet

    eff_in = check_in_at if check_in_at is not None else shift.starts_at
    eff_out = check_out_at if check_out_at is not None else shift.ends_at
    eff_break = unpaid_break_minutes or 0
    try:
        calc = calculate_timesheet_pay(
            scheduled_start=shift.starts_at,
            scheduled_end=shift.ends_at,
            actual_check_in=eff_in,
            actual_check_out=eff_out,
            pay_rate_cents=shift.pay_rate_cents,
            unpaid_break_minutes=eff_break,
        )
    except TimesheetDomainError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    timesheet = Timesheet(
        id=generate_uuid7(),
        org_id=actor.org_id,
        client_tenant_id=shift.client_tenant_id,
        work_site_id=shift.work_site_id,
        shift_id=shift.id,
        worker_id=worker_id,
        status=TimesheetStatus.APPROVED,
        check_in_at=eff_in,
        check_out_at=eff_out,
        scheduled_minutes=calc.scheduled_minutes,
        worked_minutes=calc.worked_minutes,
        unpaid_break_minutes=eff_break,
        payable_minutes=calc.payable_minutes,
        payable_hours=calc.payable_hours,
        pay_rate_cents=shift.pay_rate_cents,
        gross_pay_cents=calc.gross_pay_cents,
        currency=shift.currency,
        resolution_note=resolution_note,
        approved_by_user_id=actor.user_id,
        approved_at=now,
        version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(timesheet)
    return timesheet


async def approve_completed_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    expected_shift_version: int,
    expected_timesheet_version: int | None = None,
    unpaid_break_minutes: int | None = None,
    resolution_note: str | None = None,
    redis_client: aioredis.Redis | None = None,
) -> ShiftApprovalResult:
    """Approve a COMPLETED Shift (`COMPLETED -> APPROVED`) and its derived Timesheet."""
    shift = await _load_scoped_locked_shift(
        session,
        actor=actor,
        shift_id=shift_id,
        expected_shift_version=expected_shift_version,
        redis_client=redis_client,
    )

    if shift.status is not ShiftStatus.COMPLETED:
        raise ConflictError(
            detail=(
                "Only COMPLETED Shifts can be approved directly "
                f"(current: '{shift.status.value}')."
            )
        )
    try:
        validate_shift_transition(shift.status, ShiftStatus.APPROVED)
    except ShiftTransitionError as exc:
        raise ConflictError(detail=str(exc)) from exc

    if shift.assigned_worker_id is None:
        raise ConflictError(detail="Cannot approve a Shift without an assigned Worker.")

    now = datetime.now(UTC)
    timesheet = await _upsert_approved_timesheet(
        session,
        actor=actor,
        shift=shift,
        worker_id=shift.assigned_worker_id,
        check_in_at=None,
        check_out_at=None,
        unpaid_break_minutes=unpaid_break_minutes,
        resolution_note=resolution_note,
        expected_timesheet_version=expected_timesheet_version,
        now=now,
    )

    shift.status = ShiftStatus.APPROVED
    shift.version += 1
    shift.updated_at = now
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="shift.approved",
        resource_type="shift",
        resource_id=shift.id,
        payload={
            "shift_version": shift.version,
            "timesheet_id": str(timesheet.id),
            "timesheet_version": timesheet.version,
            "payable_minutes": timesheet.payable_minutes,
            "gross_pay_cents": timesheet.gross_pay_cents,
        },
    )
    schedule_ops_event_after_commit(
        session,
        redis_client=redis_client,
        event=build_ops_event(
            org_id=actor.org_id,
            event_type="shift.approved",
            resource_type="shift",
            resource_id=shift.id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            payload={
                "shift_id": str(shift.id),
                "shift_status": shift.status.value,
                "timesheet_id": str(timesheet.id),
            },
        ),
        task_dispatcher=_dispatch_celery_task,
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
    )
    return ShiftApprovalResult(shift=shift, timesheet=timesheet)


async def resolve_shift_exception(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    expected_shift_version: int,
    check_in_at: datetime,
    check_out_at: datetime,
    resolution_note: str,
    worker_id: uuid.UUID | None = None,
    expected_timesheet_version: int | None = None,
    unpaid_break_minutes: int = 0,
    redis_client: aioredis.Redis | None = None,
) -> ShiftApprovalResult:
    """Resolve an Exception Review item and upsert the Worker's derived Timesheet.

    When the Shift is in EXCEPTION_REVIEW, transitions `EXCEPTION_REVIEW -> APPROVED`.
    When a conflict AttendanceEvent exists on an already reassigned/completed/approved Shift,
    creates/adjusts the conflicted Worker's Timesheet without overwriting the live Shift status.
    """
    shift = await _load_scoped_locked_shift(
        session,
        actor=actor,
        shift_id=shift_id,
        expected_shift_version=expected_shift_version,
        redis_client=redis_client,
    )

    target_worker_id = worker_id or shift.assigned_worker_id
    if target_worker_id is None:
        raise UnprocessableEntityError(
            detail="worker_id is required when resolving an unassigned Shift exception."
        )

    if worker_id is not None:
        worker = await session.scalar(select(User).where(User.id == worker_id))
        if worker is None:
            raise NotFoundError(detail=f"Worker '{worker_id}' not found in this Organization.")
        if worker.role != Role.WORKER.value:
            raise UnprocessableEntityError(detail="Target user is not a Worker.")

    transition_shift = False
    if shift.status is ShiftStatus.EXCEPTION_REVIEW:
        try:
            validate_shift_transition(shift.status, ShiftStatus.APPROVED)
        except ShiftTransitionError as exc:
            raise ConflictError(detail=str(exc)) from exc
        transition_shift = True
    else:
        conflict_event = await session.scalar(
            select(AttendanceEvent.id)
            .where(
                AttendanceEvent.shift_id == shift.id,
                AttendanceEvent.worker_id == target_worker_id,
                AttendanceEvent.sync_status == SyncStatus.CONFLICT,
            )
            .limit(1)
        )
        if conflict_event is None:
            raise ConflictError(
                detail=(
                    "Only Shifts in EXCEPTION_REVIEW or with a CONFLICT Attendance Event "
                    f"can be resolved (current: '{shift.status.value}')."
                )
            )

    now = datetime.now(UTC)
    timesheet = await _upsert_approved_timesheet(
        session,
        actor=actor,
        shift=shift,
        worker_id=target_worker_id,
        check_in_at=check_in_at,
        check_out_at=check_out_at,
        unpaid_break_minutes=unpaid_break_minutes,
        resolution_note=resolution_note,
        expected_timesheet_version=expected_timesheet_version,
        now=now,
    )

    if transition_shift:
        shift.status = ShiftStatus.APPROVED
        shift.version += 1
        shift.updated_at = now
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="exception.resolved",
        resource_type="shift",
        resource_id=shift.id,
        payload={
            "shift_version": shift.version,
            "shift_status": shift.status.value,
            "timesheet_id": str(timesheet.id),
            "timesheet_version": timesheet.version,
            "worker_id": str(target_worker_id),
            "payable_minutes": timesheet.payable_minutes,
            "gross_pay_cents": timesheet.gross_pay_cents,
            "resolution_note": resolution_note,
        },
    )
    schedule_ops_event_after_commit(
        session,
        redis_client=redis_client,
        event=build_ops_event(
            org_id=actor.org_id,
            event_type="exception.resolved",
            resource_type="shift",
            resource_id=shift.id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            payload={
                "shift_id": str(shift.id),
                "shift_status": shift.status.value,
                "timesheet_id": str(timesheet.id),
            },
        ),
        task_dispatcher=_dispatch_celery_task,
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
    )
    return ShiftApprovalResult(shift=shift, timesheet=timesheet)
