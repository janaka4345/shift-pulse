"""Write handlers owned by the tenancy slice (Client Tenants and Work Sites)."""

from __future__ import annotations

import uuid

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.audit import record_audit_log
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
    is_client_tenant_in_scope,
    is_work_site_in_scope,
)
from shiftpulse_api.slices.identity.queries import get_user_scope_grants
from shiftpulse_api.slices.tenancy.domain import Geofence, GeofenceValidationError
from shiftpulse_api.slices.tenancy.models import ClientTenant, WorkSite


async def create_client_tenant(
    session: AsyncSession,
    *,
    actor: Principal,
    name: str,
    slug: str,
) -> ClientTenant:
    """Create a Client Tenant within the actor's Organization and record an audit entry."""
    tenant = ClientTenant(
        id=generate_uuid7(),
        org_id=actor.org_id,
        name=name.strip(),
        slug=slug.strip().lower(),
        is_active=True,
    )
    session.add(tenant)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError(
            detail=f"Client Tenant slug '{tenant.slug}' already exists in this Organization."
        ) from exc

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="client_tenant.created",
        resource_type="client_tenant",
        resource_id=tenant.id,
        payload={"name": tenant.name, "slug": tenant.slug},
    )
    return tenant


async def update_client_tenant(
    session: AsyncSession,
    *,
    actor: Principal,
    client_tenant_id: uuid.UUID,
    name: str | None = None,
    slug: str | None = None,
    is_active: bool | None = None,
) -> ClientTenant:
    """Update a Client Tenant and record an audit entry in the same transaction."""
    tenant = await session.scalar(select(ClientTenant).where(ClientTenant.id == client_tenant_id))
    if tenant is None:
        raise NotFoundError(detail=f"Client Tenant '{client_tenant_id}' not found.")

    changes: dict[str, str] = {}
    if name is not None:
        tenant.name = name.strip()
        changes["name"] = tenant.name
    if slug is not None:
        tenant.slug = slug.strip().lower()
        changes["slug"] = tenant.slug
    if is_active is not None:
        tenant.is_active = is_active
        changes["is_active"] = str(is_active).lower()

    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError(
            detail=f"Client Tenant slug '{tenant.slug}' already exists in this Organization."
        ) from exc

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="client_tenant.updated",
        resource_type="client_tenant",
        resource_id=tenant.id,
        payload=changes,
    )
    return tenant


async def deactivate_client_tenant(
    session: AsyncSession,
    *,
    actor: Principal,
    client_tenant_id: uuid.UUID,
) -> ClientTenant:
    """Deactivate a Client Tenant and record an audit entry in the same transaction."""
    tenant = await session.scalar(select(ClientTenant).where(ClientTenant.id == client_tenant_id))
    if tenant is None:
        raise NotFoundError(detail=f"Client Tenant '{client_tenant_id}' not found.")

    tenant.is_active = False
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="client_tenant.deactivated",
        resource_type="client_tenant",
        resource_id=tenant.id,
        payload={"is_active": "false"},
    )
    return tenant


async def create_work_site(
    session: AsyncSession,
    *,
    actor: Principal,
    client_tenant_id: uuid.UUID,
    name: str,
    address: str,
    timezone: str,
    latitude: float,
    longitude: float,
    radius_meters: int,
    redis_client: aioredis.Redis | None = None,
) -> WorkSite:
    """Create a Work Site with a validated circular Geofence and record an audit entry."""
    try:
        geofence = Geofence(
            latitude=latitude,
            longitude=longitude,
            radius_meters=radius_meters,
        )
    except GeofenceValidationError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    tenant = await session.scalar(select(ClientTenant).where(ClientTenant.id == client_tenant_id))
    if tenant is None:
        raise NotFoundError(detail=f"Client Tenant '{client_tenant_id}' not found.")

    if actor.role == Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=actor.org_id,
            user_id=actor.user_id,
            redis_client=redis_client,
        )
        # Creating a Work Site under a Client Tenant requires Client Tenant wildcard or org wildcard
        has_tenant_wildcard = any(
            (g.client_tenant_id is None and g.work_site_id is None)
            or (g.client_tenant_id == client_tenant_id and g.work_site_id is None)
            for g in grants
        )
        if not (has_tenant_wildcard and is_client_tenant_in_scope(grants, client_tenant_id)):
            raise ForbiddenError(
                detail="Creating a Work Site requires Client Tenant-level scope."
            )

    site = WorkSite(
        id=generate_uuid7(),
        org_id=actor.org_id,
        client_tenant_id=client_tenant_id,
        name=name.strip(),
        address=address.strip(),
        timezone=timezone.strip(),
        latitude=geofence.latitude,
        longitude=geofence.longitude,
        radius_meters=geofence.radius_meters,
        is_active=True,
    )
    session.add(site)
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="work_site.created",
        resource_type="work_site",
        resource_id=site.id,
        payload={
            "client_tenant_id": str(site.client_tenant_id),
            "name": site.name,
            "radius_meters": str(site.radius_meters),
        },
    )
    return site


async def update_work_site(
    session: AsyncSession,
    *,
    actor: Principal,
    work_site_id: uuid.UUID,
    name: str | None = None,
    address: str | None = None,
    timezone: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    radius_meters: int | None = None,
    is_active: bool | None = None,
    redis_client: aioredis.Redis | None = None,
) -> WorkSite:
    """Update a Work Site & circular Geofence, enforcing Site Manager scope grants."""
    site = await session.scalar(select(WorkSite).where(WorkSite.id == work_site_id))
    if site is None:
        raise NotFoundError(detail=f"Work Site '{work_site_id}' not found.")

    if actor.role == Role.SITE_MANAGER:
        grants = await get_user_scope_grants(
            session,
            org_id=actor.org_id,
            user_id=actor.user_id,
            redis_client=redis_client,
        )
        if not is_work_site_in_scope(grants, site.client_tenant_id, site.id):
            raise ForbiddenError(detail="Work Site is outside your granted scope.")

    next_lat = latitude if latitude is not None else site.latitude
    next_lng = longitude if longitude is not None else site.longitude
    next_radius = radius_meters if radius_meters is not None else site.radius_meters
    try:
        geofence = Geofence(latitude=next_lat, longitude=next_lng, radius_meters=next_radius)
    except GeofenceValidationError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    changes: dict[str, str] = {}
    if name is not None:
        site.name = name.strip()
        changes["name"] = site.name
    if address is not None:
        site.address = address.strip()
        changes["address"] = site.address
    if timezone is not None:
        site.timezone = timezone.strip()
        changes["timezone"] = site.timezone
    if latitude is not None:
        site.latitude = geofence.latitude
        changes["latitude"] = str(site.latitude)
    if longitude is not None:
        site.longitude = geofence.longitude
        changes["longitude"] = str(site.longitude)
    if radius_meters is not None:
        site.radius_meters = geofence.radius_meters
        changes["radius_meters"] = str(site.radius_meters)
    if is_active is not None:
        site.is_active = is_active
        changes["is_active"] = str(is_active).lower()

    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="work_site.updated",
        resource_type="work_site",
        resource_id=site.id,
        payload=changes,
    )
    return site
