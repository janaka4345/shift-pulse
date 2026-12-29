"""Read-only CQRS queries owned by the attendance slice."""

from __future__ import annotations

import uuid

import redis.asyncio as aioredis
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.slices.attendance.domain import SyncStatus
from shiftpulse_api.slices.attendance.models import AttendanceEvent
from shiftpulse_api.slices.identity.domain import Principal, Role
from shiftpulse_api.slices.identity.queries import get_user_scope_grants
from shiftpulse_api.slices.shifts.models import Shift


async def list_attendance_events(
    session: AsyncSession,
    *,
    principal: Principal,
    shift_id: uuid.UUID | None = None,
    worker_id: uuid.UUID | None = None,
    sync_status: SyncStatus | None = None,
    redis_client: aioredis.Redis | None = None,
) -> list[AttendanceEvent]:
    """List Attendance Events visible to the caller under RLS and hierarchical scoping."""
    stmt = select(AttendanceEvent).order_by(AttendanceEvent.server_received_at.desc())
    if shift_id is not None:
        stmt = stmt.where(AttendanceEvent.shift_id == shift_id)
    if worker_id is not None:
        stmt = stmt.where(AttendanceEvent.worker_id == worker_id)
    if sync_status is not None:
        stmt = stmt.where(AttendanceEvent.sync_status == sync_status)

    if principal.role is Role.WORKER:
        stmt = stmt.where(AttendanceEvent.worker_id == principal.user_id)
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
                    clauses.append(Shift.client_tenant_id == g.client_tenant_id)
                elif g.client_tenant_id is not None and g.work_site_id is not None:
                    clauses.append(
                        (Shift.client_tenant_id == g.client_tenant_id)
                        & (Shift.work_site_id == g.work_site_id)
                    )
            if not clauses:
                return []
            stmt = stmt.join(Shift, Shift.id == AttendanceEvent.shift_id).where(or_(*clauses))

    result = await session.execute(stmt)
    return list(result.scalars().all())
