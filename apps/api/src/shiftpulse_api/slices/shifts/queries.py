"""Read-only CQRS queries owned by the shifts slice."""

from __future__ import annotations

import uuid

import redis.asyncio as aioredis
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.problems import ForbiddenError, NotFoundError
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    is_work_site_in_scope,
)
from shiftpulse_api.slices.identity.queries import get_user_scope_grants
from shiftpulse_api.slices.shifts.domain import ShiftStatus
from shiftpulse_api.slices.shifts.models import Shift


async def list_shifts(
    session: AsyncSession,
    *,
    principal: Principal,
    status: ShiftStatus | None = None,
    work_site_id: uuid.UUID | None = None,
    client_tenant_id: uuid.UUID | None = None,
    redis_client: aioredis.Redis | None = None,
) -> list[Shift]:
    """List Shifts visible to the caller within their Organization.

    - Org Admin / Ops Dispatcher / Payroll Admin: all Shifts in the Organization.
    - Site Manager: only Shifts whose `(client_tenant_id, work_site_id)` is in scope.
    - Worker: only `PUBLISHED` Shifts in the Organization or Shifts assigned to them.
    """
    stmt = select(Shift).order_by(Shift.starts_at.asc())
    if status is not None:
        stmt = stmt.where(Shift.status == status)
    if work_site_id is not None:
        stmt = stmt.where(Shift.work_site_id == work_site_id)
    if client_tenant_id is not None:
        stmt = stmt.where(Shift.client_tenant_id == client_tenant_id)

    if principal.role == Role.WORKER:
        stmt = stmt.where(
            or_(
                Shift.status == ShiftStatus.PUBLISHED,
                Shift.assigned_worker_id == principal.user_id,
            )
        )

    rows = list((await session.execute(stmt)).scalars().all())

    if principal.role == Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            redis_client=redis_client,
        )
        return [
            row
            for row in rows
            if is_work_site_in_scope(grants, row.client_tenant_id, row.work_site_id)
        ]

    return rows


async def get_shift(
    session: AsyncSession,
    *,
    principal: Principal,
    shift_id: uuid.UUID,
    redis_client: aioredis.Redis | None = None,
) -> Shift:
    """Return a single Shift enforcing Site Manager scope and Worker visibility."""
    shift = await session.scalar(select(Shift).where(Shift.id == shift_id))
    if shift is None:
        raise NotFoundError(detail=f"Shift '{shift_id}' not found.")

    if principal.role == Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            redis_client=redis_client,
        )
        if not is_work_site_in_scope(grants, shift.client_tenant_id, shift.work_site_id):
            raise ForbiddenError(detail="Shift is outside your granted scope.")
    elif principal.role == Role.WORKER:
        if (
            shift.status != ShiftStatus.PUBLISHED
            and shift.assigned_worker_id != principal.user_id
        ):
            raise ForbiddenError(detail="Workers can only view open or own assigned Shifts.")

    return shift
