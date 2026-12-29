"""Write handlers owned by the timesheets slice (Shift approval & Exception resolution)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.audit import record_audit_log
from shiftpulse_api.shared.events import build_ops_event, schedule_ops_event_after_commit
from shiftpulse_api.shared.problems import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableEntityError,
)
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    is_work_site_in_scope,
)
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


async def _assert_manager_scope(
    session: AsyncSession,
    *,
    actor: Principal,
    client_tenant_id: uuid.UUID,
    work_site_id: uuid.UUID,
    redis_client: aioredis.Redis | None,
) -> None:
    if actor.role is not Role.SITE_MANAGER:
        return
    grants = await get_user_scope_grants(
        session,
        org_id=actor.org_id,
        user_id=actor.user_id,
        redis_client=redis_client,
    )
    if not is_work_site_in_scope(grants, client_tenant_id, work_site_id):
        raise ForbiddenError(detail="Work Site is outside your granted scope.")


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
    shift = await session.scalar(select(Shift).where(Shift.id == shift_id).with_for_update())
    if shift is None:
        raise NotFoundError(detail=f"Shift '{shift_id}' not found.")

    await _assert_manager_scope(
        session,
        actor=actor,
        client_tenant_id=shift.client_tenant_id,
        work_site_id=shift.work_site_id,
        redis_client=redis_client,
    )

    try:
        check_optimistic_version(
            current_version=shift.version, expected_version=expected_shift_version
        )
    except ShiftVersionConflictError as exc:
        raise ConflictError(detail=str(exc)) from exc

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

    timesheet = await session.scalar(
        select(Timesheet)
        .where(
            Timesheet.shift_id == shift.id,
            Timesheet.worker_id == shift.assigned_worker_id,
        )
        .with_for_update()
    )
    now = datetime.now(UTC)

    if timesheet is not None:
        if expected_timesheet_version is not None:
            try:
                check_timesheet_version(
                    current_version=timesheet.version,
                    expected_version=expected_timesheet_version,
                )
            except TimesheetVersionConflictError as exc:
                raise ConflictError(detail=str(exc)) from exc

        effective_break = (
            unpaid_break_minutes
            if unpaid_break_minutes is not None
            else timesheet.unpaid_break_minutes
        )
        try:
            calc = calculate_timesheet_pay(
                scheduled_start=shift.starts_at,
                scheduled_end=shift.ends_at,
                actual_check_in=timesheet.check_in_at,
                actual_check_out=timesheet.check_out_at,
                pay_rate_cents=shift.pay_rate_cents,
                unpaid_break_minutes=effective_break,
            )
        except TimesheetDomainError as exc:
            raise UnprocessableEntityError(detail=str(exc)) from exc

        timesheet.unpaid_break_minutes = effective_break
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
    else:
        effective_break = unpaid_break_minutes or 0
        try:
            calc = calculate_timesheet_pay(
                scheduled_start=shift.starts_at,
                scheduled_end=shift.ends_at,
                actual_check_in=shift.starts_at,
                actual_check_out=shift.ends_at,
                pay_rate_cents=shift.pay_rate_cents,
                unpaid_break_minutes=effective_break,
            )
        except TimesheetDomainError as exc:
            raise UnprocessableEntityError(detail=str(exc)) from exc

        timesheet = Timesheet(
            id=generate_uuid7(),
            org_id=actor.org_id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            shift_id=shift.id,
            worker_id=shift.assigned_worker_id,
            status=TimesheetStatus.APPROVED,
            check_in_at=shift.starts_at,
            check_out_at=shift.ends_at,
            scheduled_minutes=calc.scheduled_minutes,
            worked_minutes=calc.worked_minutes,
            unpaid_break_minutes=effective_break,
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
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
        celery_kwargs={
            "org_id": str(actor.org_id),
            "event_type": "shift.approved",
            "resource_type": "shift",
            "resource_id": str(shift.id),
        },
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
    """Resolve an EXCEPTION_REVIEW Shift (`EXCEPTION_REVIEW -> APPROVED`) and upsert Timesheet."""
    shift = await session.scalar(select(Shift).where(Shift.id == shift_id).with_for_update())
    if shift is None:
        raise NotFoundError(detail=f"Shift '{shift_id}' not found.")

    await _assert_manager_scope(
        session,
        actor=actor,
        client_tenant_id=shift.client_tenant_id,
        work_site_id=shift.work_site_id,
        redis_client=redis_client,
    )

    try:
        check_optimistic_version(
            current_version=shift.version, expected_version=expected_shift_version
        )
    except ShiftVersionConflictError as exc:
        raise ConflictError(detail=str(exc)) from exc

    if shift.status is not ShiftStatus.EXCEPTION_REVIEW:
        raise ConflictError(
            detail=(
                "Only Shifts in EXCEPTION_REVIEW can be resolved "
                f"(current: '{shift.status.value}')."
            )
        )
    try:
        validate_shift_transition(shift.status, ShiftStatus.APPROVED)
    except ShiftTransitionError as exc:
        raise ConflictError(detail=str(exc)) from exc

    target_worker_id = worker_id or shift.assigned_worker_id
    if target_worker_id is None:
        raise UnprocessableEntityError(
            detail="worker_id is required when resolving an unassigned Shift exception."
        )

    try:
        calc = calculate_timesheet_pay(
            scheduled_start=shift.starts_at,
            scheduled_end=shift.ends_at,
            actual_check_in=check_in_at,
            actual_check_out=check_out_at,
            pay_rate_cents=shift.pay_rate_cents,
            unpaid_break_minutes=unpaid_break_minutes,
        )
    except TimesheetDomainError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    timesheet = await session.scalar(
        select(Timesheet)
        .where(
            Timesheet.shift_id == shift.id,
            Timesheet.worker_id == target_worker_id,
        )
        .with_for_update()
    )
    now = datetime.now(UTC)

    if timesheet is not None:
        if expected_timesheet_version is not None:
            try:
                check_timesheet_version(
                    current_version=timesheet.version,
                    expected_version=expected_timesheet_version,
                )
            except TimesheetVersionConflictError as exc:
                raise ConflictError(detail=str(exc)) from exc

        timesheet.check_in_at = check_in_at
        timesheet.check_out_at = check_out_at
        timesheet.scheduled_minutes = calc.scheduled_minutes
        timesheet.worked_minutes = calc.worked_minutes
        timesheet.unpaid_break_minutes = unpaid_break_minutes
        timesheet.payable_minutes = calc.payable_minutes
        timesheet.payable_hours = calc.payable_hours
        timesheet.pay_rate_cents = shift.pay_rate_cents
        timesheet.gross_pay_cents = calc.gross_pay_cents
        timesheet.status = TimesheetStatus.APPROVED
        timesheet.resolution_note = resolution_note
        timesheet.approved_by_user_id = actor.user_id
        timesheet.approved_at = now
        timesheet.version += 1
        timesheet.updated_at = now
    else:
        timesheet = Timesheet(
            id=generate_uuid7(),
            org_id=actor.org_id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            shift_id=shift.id,
            worker_id=target_worker_id,
            status=TimesheetStatus.APPROVED,
            check_in_at=check_in_at,
            check_out_at=check_out_at,
            scheduled_minutes=calc.scheduled_minutes,
            worked_minutes=calc.worked_minutes,
            unpaid_break_minutes=unpaid_break_minutes,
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
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
        celery_kwargs={
            "org_id": str(actor.org_id),
            "event_type": "exception.resolved",
            "resource_type": "shift",
            "resource_id": str(shift.id),
        },
    )
    return ShiftApprovalResult(shift=shift, timesheet=timesheet)
