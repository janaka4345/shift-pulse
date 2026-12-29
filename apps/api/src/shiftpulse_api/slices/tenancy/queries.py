"""Read-only CQRS queries owned by the tenancy slice."""

from __future__ import annotations

import uuid

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.problems import ForbiddenError, NotFoundError
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    is_client_tenant_in_scope,
    is_work_site_in_scope,
)
from shiftpulse_api.slices.identity.queries import get_user_scope_grants
from shiftpulse_api.slices.tenancy.models import ClientTenant, WorkSite


async def list_client_tenants(
    session: AsyncSession,
    *,
    principal: Principal,
    redis_client: aioredis.Redis | None = None,
) -> list[ClientTenant]:
    """List Client Tenants visible to the caller within their Organization."""
    rows = list(
        (await session.execute(select(ClientTenant).order_by(ClientTenant.name.asc())))
        .scalars()
        .all()
    )
    if principal.role != Role.SITE_MANAGER:
        return rows

    grants = await get_user_scope_grants(
        session,
        org_id=principal.org_id,
        user_id=principal.user_id,
        redis_client=redis_client,
    )
    return [row for row in rows if is_client_tenant_in_scope(grants, row.id)]


async def get_client_tenant(
    session: AsyncSession,
    *,
    principal: Principal,
    client_tenant_id: uuid.UUID,
    redis_client: aioredis.Redis | None = None,
) -> ClientTenant:
    """Return a single Client Tenant, enforcing Site Manager scope grants."""
    tenant = await session.scalar(select(ClientTenant).where(ClientTenant.id == client_tenant_id))
    if tenant is None:
        raise NotFoundError(detail=f"Client Tenant '{client_tenant_id}' not found.")

    if principal.role == Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            redis_client=redis_client,
        )
        if not is_client_tenant_in_scope(grants, tenant.id):
            raise ForbiddenError(detail="Client Tenant is outside your granted scope.")

    return tenant


async def list_work_sites(
    session: AsyncSession,
    *,
    principal: Principal,
    client_tenant_id: uuid.UUID | None = None,
    redis_client: aioredis.Redis | None = None,
) -> list[WorkSite]:
    """List Work Sites visible to the caller within their Organization."""
    stmt = select(WorkSite).order_by(WorkSite.name.asc())
    if client_tenant_id is not None:
        stmt = stmt.where(WorkSite.client_tenant_id == client_tenant_id)
    rows = list((await session.execute(stmt)).scalars().all())

    if principal.role != Role.SITE_MANAGER:
        return rows

    grants = await get_user_scope_grants(
        session,
        org_id=principal.org_id,
        user_id=principal.user_id,
        redis_client=redis_client,
    )
    return [row for row in rows if is_work_site_in_scope(grants, row.client_tenant_id, row.id)]


async def get_work_site(
    session: AsyncSession,
    *,
    principal: Principal,
    work_site_id: uuid.UUID,
    redis_client: aioredis.Redis | None = None,
) -> WorkSite:
    """Return a single Work Site, enforcing Site Manager scope grants."""
    site = await session.scalar(select(WorkSite).where(WorkSite.id == work_site_id))
    if site is None:
        raise NotFoundError(detail=f"Work Site '{work_site_id}' not found.")

    if principal.role == Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            redis_client=redis_client,
        )
        if not is_work_site_in_scope(grants, site.client_tenant_id, site.id):
            raise ForbiddenError(detail="Work Site is outside your granted scope.")

    return site
