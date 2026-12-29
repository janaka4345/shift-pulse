"""Read-only CQRS queries owned by the timesheets slice."""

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
from shiftpulse_api.slices.timesheets.domain import TimesheetStatus
from shiftpulse_api.slices.timesheets.models import Timesheet


async def list_timesheets(
    session: AsyncSession,
    *,
    principal: Principal,
    status: TimesheetStatus | None = None,
    shift_id: uuid.UUID | None = None,
    worker_id: uuid.UUID | None = None,
    client_tenant_id: uuid.UUID | None = None,
    work_site_id: uuid.UUID | None = None,
    redis_client: aioredis.Redis | None = None,
) -> list[Timesheet]:
    """List Timesheets visible to the caller under RLS and hierarchical scoping."""
    stmt = select(Timesheet).order_by(Timesheet.created_at.desc())
    if status is not None:
        stmt = stmt.where(Timesheet.status == status)
    if shift_id is not None:
        stmt = stmt.where(Timesheet.shift_id == shift_id)
    if worker_id is not None:
        stmt = stmt.where(Timesheet.worker_id == worker_id)
    if client_tenant_id is not None:
        stmt = stmt.where(Timesheet.client_tenant_id == client_tenant_id)
    if work_site_id is not None:
        stmt = stmt.where(Timesheet.work_site_id == work_site_id)

    if principal.role is Role.WORKER:
        stmt = stmt.where(Timesheet.worker_id == principal.user_id)
    elif principal.role is Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            redis_client=redis_client,
        )
        if not grants:
            return []
        if not any(g.client_tenant_id is None and g.work_site_id is None for g in grants):
            clauses = []
            for g in grants:
                if g.client_tenant_id is not None and g.work_site_id is None:
                    clauses.append(Timesheet.client_tenant_id == g.client_tenant_id)
                elif g.client_tenant_id is not None and g.work_site_id is not None:
                    clauses.append(
                        (Timesheet.client_tenant_id == g.client_tenant_id)
                        & (Timesheet.work_site_id == g.work_site_id)
                    )
            if not clauses:
                return []
            stmt = stmt.where(or_(*clauses))

    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_timesheet(
    session: AsyncSession,
    *,
    principal: Principal,
    timesheet_id: uuid.UUID,
    redis_client: aioredis.Redis | None = None,
) -> Timesheet:
    """Retrieve a single Timesheet enforcing Worker self-scope and Site Manager scope."""
    row = await session.scalar(select(Timesheet).where(Timesheet.id == timesheet_id))
    if row is None:
        raise NotFoundError(detail=f"Timesheet '{timesheet_id}' not found.")

    if principal.role is Role.WORKER and row.worker_id != principal.user_id:
        raise ForbiddenError(detail="Workers can only view their own Timesheets.")

    if principal.role is Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            redis_client=redis_client,
        )
        if not is_work_site_in_scope(grants, row.client_tenant_id, row.work_site_id):
            raise ForbiddenError(detail="Timesheet is outside your granted scope.")

    return row
