"""Write handlers owned by the shifts slice (CRUD, transitions, locking, atomic claim)."""

from __future__ import annotations

import uuid
from datetime import datetime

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
from shiftpulse_api.slices.identity.models import User
from shiftpulse_api.slices.identity.queries import get_user_scope_grants
from shiftpulse_api.slices.shifts.domain import (
    ShiftClaimError,
    ShiftStatus,
    ShiftTransitionError,
    ShiftVersionConflictError,
    ShiftWindowError,
    check_optimistic_version,
    validate_shift_claim,
    validate_shift_editable,
    validate_shift_transition,
    validate_shift_window,
)
from shiftpulse_api.slices.shifts.models import Shift
from shiftpulse_api.slices.tenancy.models import ClientTenant, WorkSite


async def _assert_manager_site_scope(
    session: AsyncSession,
    *,
    actor: Principal,
    client_tenant_id: uuid.UUID,
    work_site_id: uuid.UUID,
    redis_client: aioredis.Redis | None,
) -> None:
    if actor.role != Role.SITE_MANAGER:
        return
    grants = await get_user_scope_grants(
        session,
        org_id=actor.org_id,
        user_id=actor.user_id,
        redis_client=redis_client,
    )
    if not is_work_site_in_scope(grants, client_tenant_id, work_site_id):
        raise ForbiddenError(detail="Work Site is outside your granted scope.")


async def _load_locked_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    expected_version: int,
    redis_client: aioredis.Redis | None,
) -> Shift:
    """Lock a Shift row, enforce Site Manager scope, and verify optimistic version."""
    shift = await session.scalar(select(Shift).where(Shift.id == shift_id).with_for_update())
    if shift is None:
        raise NotFoundError(detail=f"Shift '{shift_id}' not found.")

    await _assert_manager_site_scope(
        session,
        actor=actor,
        client_tenant_id=shift.client_tenant_id,
        work_site_id=shift.work_site_id,
        redis_client=redis_client,
    )

    try:
        check_optimistic_version(current_version=shift.version, expected_version=expected_version)
    except ShiftVersionConflictError as exc:
        raise ConflictError(detail=str(exc)) from exc

    return shift


async def create_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    work_site_id: uuid.UUID,
    role_required: str,
    starts_at: datetime,
    ends_at: datetime,
    pay_rate_cents: int,
    currency: str = "USD",
    notes: str | None = None,
    redis_client: aioredis.Redis | None = None,
) -> Shift:
    """Create a DRAFT Shift at a Work Site and record an audit log entry."""
    try:
        validate_shift_window(starts_at, ends_at)
    except ShiftWindowError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    site = await session.scalar(select(WorkSite).where(WorkSite.id == work_site_id))
    if site is None:
        raise NotFoundError(detail=f"Work Site '{work_site_id}' not found.")
    if not site.is_active:
        raise ConflictError(detail=f"Work Site '{work_site_id}' is deactivated.")

    tenant = await session.scalar(
        select(ClientTenant).where(ClientTenant.id == site.client_tenant_id)
    )
    if tenant is None or not tenant.is_active:
        raise ConflictError(detail="Parent Client Tenant is deactivated.")

    await _assert_manager_site_scope(
        session,
        actor=actor,
        client_tenant_id=site.client_tenant_id,
        work_site_id=site.id,
        redis_client=redis_client,
    )

    shift = Shift(
        id=generate_uuid7(),
        org_id=actor.org_id,
        client_tenant_id=site.client_tenant_id,
        work_site_id=site.id,
        assigned_worker_id=None,
        status=ShiftStatus.DRAFT,
        role_required=role_required.strip(),
        starts_at=starts_at,
        ends_at=ends_at,
        pay_rate_cents=pay_rate_cents,
        currency=currency.strip().upper(),
        notes=notes,
        version=1,
    )
    session.add(shift)
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="shift.created",
        resource_type="shift",
        resource_id=shift.id,
        payload={
            "work_site_id": str(shift.work_site_id),
            "status": shift.status.value,
            "role_required": shift.role_required,
        },
    )
    schedule_ops_event_after_commit(
        session,
        redis_client=redis_client,
        event=build_ops_event(
            org_id=actor.org_id,
            event_type="shift.created",
            resource_type="shift",
            resource_id=shift.id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            payload={"shift_id": str(shift.id), "status": shift.status.value},
        ),
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
        celery_kwargs={
            "org_id": str(actor.org_id),
            "event_type": "shift.created",
            "resource_type": "shift",
            "resource_id": str(shift.id),
        },
    )
    return shift


async def update_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    expected_version: int,
    role_required: str | None = None,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
    pay_rate_cents: int | None = None,
    currency: str | None = None,
    notes: str | None = None,
    redis_client: aioredis.Redis | None = None,
) -> Shift:
    """Update a Shift with optimistic version conflict protection and audit logging."""
    shift = await _load_locked_shift(
        session,
        actor=actor,
        shift_id=shift_id,
        expected_version=expected_version,
        redis_client=redis_client,
    )

    try:
        validate_shift_editable(shift.status)
    except ShiftTransitionError as exc:
        raise ConflictError(detail=str(exc)) from exc

    next_starts = starts_at if starts_at is not None else shift.starts_at
    next_ends = ends_at if ends_at is not None else shift.ends_at
    try:
        validate_shift_window(next_starts, next_ends)
    except ShiftWindowError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    changes: dict[str, str] = {}
    if role_required is not None:
        shift.role_required = role_required.strip()
        changes["role_required"] = shift.role_required
    if starts_at is not None:
        shift.starts_at = starts_at
        changes["starts_at"] = starts_at.isoformat()
    if ends_at is not None:
        shift.ends_at = ends_at
        changes["ends_at"] = ends_at.isoformat()
    if pay_rate_cents is not None:
        shift.pay_rate_cents = pay_rate_cents
        changes["pay_rate_cents"] = str(pay_rate_cents)
    if currency is not None:
        shift.currency = currency.strip().upper()
        changes["currency"] = shift.currency
    if notes is not None:
        shift.notes = notes
        changes["notes"] = notes

    shift.version += 1
    changes["version"] = str(shift.version)
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="shift.updated",
        resource_type="shift",
        resource_id=shift.id,
        payload=changes,
    )
    return shift


async def publish_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    expected_version: int,
    redis_client: aioredis.Redis | None = None,
) -> Shift:
    """Transition a DRAFT Shift to PUBLISHED with optimistic locking and audit logging."""
    shift = await _load_locked_shift(
        session,
        actor=actor,
        shift_id=shift_id,
        expected_version=expected_version,
        redis_client=redis_client,
    )

    try:
        validate_shift_transition(shift.status, ShiftStatus.PUBLISHED)
    except ShiftTransitionError as exc:
        raise ConflictError(detail=str(exc)) from exc

    shift.status = ShiftStatus.PUBLISHED
    shift.version += 1
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="shift.published",
        resource_type="shift",
        resource_id=shift.id,
        payload={"status": shift.status.value, "version": str(shift.version)},
    )
    schedule_ops_event_after_commit(
        session,
        redis_client=redis_client,
        event=build_ops_event(
            org_id=actor.org_id,
            event_type="shift.published",
            resource_type="shift",
            resource_id=shift.id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            payload={"shift_id": str(shift.id), "status": shift.status.value},
        ),
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
        celery_kwargs={
            "org_id": str(actor.org_id),
            "event_type": "shift.published",
            "resource_type": "shift",
            "resource_id": str(shift.id),
        },
    )
    return shift


async def assign_shift(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    worker_id: uuid.UUID,
    expected_version: int,
    redis_client: aioredis.Redis | None = None,
) -> Shift:
    """Assign a DRAFT or PUBLISHED Shift directly to an eligible Worker in the Organization."""
    shift = await _load_locked_shift(
        session,
        actor=actor,
        shift_id=shift_id,
        expected_version=expected_version,
        redis_client=redis_client,
    )

    worker = await session.scalar(select(User).where(User.id == worker_id))
    if worker is None:
        raise NotFoundError(detail=f"Worker '{worker_id}' not found in this Organization.")
    if worker.role != Role.WORKER.value or not worker.is_active:
        raise UnprocessableEntityError(detail="Target user is not an active Worker.")

    try:
        validate_shift_transition(shift.status, ShiftStatus.ASSIGNED)
    except ShiftTransitionError as exc:
        raise ConflictError(detail=str(exc)) from exc

    shift.status = ShiftStatus.ASSIGNED
    shift.assigned_worker_id = worker.id
    shift.version += 1
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="shift.assigned",
        resource_type="shift",
        resource_id=shift.id,
        payload={
            "status": shift.status.value,
            "assigned_worker_id": str(worker.id),
            "version": str(shift.version),
        },
    )
    schedule_ops_event_after_commit(
        session,
        redis_client=redis_client,
        event=build_ops_event(
            org_id=actor.org_id,
            event_type="shift.assigned",
            resource_type="shift",
            resource_id=shift.id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            payload={
                "shift_id": str(shift.id),
                "status": shift.status.value,
                "assigned_worker_id": str(worker.id),
            },
        ),
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
        celery_kwargs={
            "org_id": str(actor.org_id),
            "event_type": "shift.assigned",
            "resource_type": "shift",
            "resource_id": str(shift.id),
        },
    )
    return shift


async def claim_shift_atomically(
    session: AsyncSession,
    *,
    actor: Principal,
    shift_id: uuid.UUID,
    redis_client: aioredis.Redis | None = None,
) -> Shift:
    """Atomically claim a PUBLISHED Shift for the calling Worker using SELECT ... FOR UPDATE."""
    shift = await session.scalar(select(Shift).where(Shift.id == shift_id).with_for_update())
    if shift is None:
        raise NotFoundError(detail=f"Shift '{shift_id}' not found.")

    try:
        validate_shift_claim(shift.status, shift.assigned_worker_id)
        validate_shift_transition(shift.status, ShiftStatus.ASSIGNED)
    except (ShiftClaimError, ShiftTransitionError) as exc:
        raise ConflictError(detail=str(exc)) from exc

    shift.status = ShiftStatus.ASSIGNED
    shift.assigned_worker_id = actor.user_id
    shift.version += 1
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="shift.claimed",
        resource_type="shift",
        resource_id=shift.id,
        payload={
            "status": shift.status.value,
            "assigned_worker_id": str(actor.user_id),
            "version": str(shift.version),
        },
    )
    schedule_ops_event_after_commit(
        session,
        redis_client=redis_client,
        event=build_ops_event(
            org_id=actor.org_id,
            event_type="shift.claimed",
            resource_type="shift",
            resource_id=shift.id,
            client_tenant_id=shift.client_tenant_id,
            work_site_id=shift.work_site_id,
            payload={
                "shift_id": str(shift.id),
                "status": shift.status.value,
                "assigned_worker_id": str(actor.user_id),
            },
        ),
        celery_task_name="shiftpulse.ops.record_operational_event",
        celery_queue="default",
        celery_kwargs={
            "org_id": str(actor.org_id),
            "event_type": "shift.claimed",
            "resource_type": "shift",
            "resource_id": str(shift.id),
        },
    )
    return shift
