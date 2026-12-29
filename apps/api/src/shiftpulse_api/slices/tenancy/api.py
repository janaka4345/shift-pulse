"""Tenancy slice FastAPI endpoints for Client Tenants and Work Sites."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field

from shiftpulse_api.shared.problems import ProblemDetail
from shiftpulse_api.shared.redis import get_or_create_redis_client
from shiftpulse_api.slices.identity.deps import RlsSession, require_permission
from shiftpulse_api.slices.identity.domain import Principal
from shiftpulse_api.slices.tenancy.handlers import (
    create_client_tenant,
    create_work_site,
    deactivate_client_tenant,
    update_client_tenant,
    update_work_site,
)
from shiftpulse_api.slices.tenancy.models import ClientTenant, WorkSite
from shiftpulse_api.slices.tenancy.queries import (
    get_client_tenant,
    get_work_site,
    list_client_tenants,
    list_work_sites,
)


class ClientTenantCreateRequest(BaseModel):
    """Create a Client Tenant under the authenticated Organization."""

    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$")


class ClientTenantUpdateRequest(BaseModel):
    """Update a Client Tenant's attributes."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    slug: str | None = Field(
        default=None, min_length=1, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*$"
    )
    is_active: bool | None = None


class ClientTenantResponse(BaseModel):
    """Client Tenant DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ClientTenantListResponse(BaseModel):
    """List of Client Tenants."""

    items: list[ClientTenantResponse]


class WorkSiteCreateRequest(BaseModel):
    """Create a Work Site with a circular Geofence."""

    client_tenant_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=500)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    radius_meters: int = Field(ge=1, le=50000)


class WorkSiteUpdateRequest(BaseModel):
    """Update a Work Site or its circular Geofence."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    address: str | None = Field(default=None, min_length=1, max_length=500)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    radius_meters: int | None = Field(default=None, ge=1, le=50000)
    is_active: bool | None = None


class WorkSiteResponse(BaseModel):
    """Work Site DTO including circular Geofence coordinates."""

    id: uuid.UUID
    org_id: uuid.UUID
    client_tenant_id: uuid.UUID
    name: str
    address: str
    timezone: str
    latitude: float
    longitude: float
    radius_meters: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WorkSiteListResponse(BaseModel):
    """List of Work Sites."""

    items: list[WorkSiteResponse]


def _to_client_tenant_dto(row: ClientTenant) -> ClientTenantResponse:
    return ClientTenantResponse(
        id=row.id,
        org_id=row.org_id,
        name=row.name,
        slug=row.slug,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_work_site_dto(row: WorkSite) -> WorkSiteResponse:
    return WorkSiteResponse(
        id=row.id,
        org_id=row.org_id,
        client_tenant_id=row.client_tenant_id,
        name=row.name,
        address=row.address,
        timezone=row.timezone,
        latitude=row.latitude,
        longitude=row.longitude,
        radius_meters=row.radius_meters,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


router = APIRouter(
    prefix="/api/v1",
    tags=["tenancy"],
    responses={
        401: {"model": ProblemDetail, "description": "Unauthorized"},
        403: {"model": ProblemDetail, "description": "Forbidden"},
        404: {"model": ProblemDetail, "description": "Not Found"},
        409: {"model": ProblemDetail, "description": "Conflict"},
        422: {"model": ProblemDetail, "description": "Validation Error"},
    },
)


@router.post(
    "/client-tenants",
    response_model=ClientTenantResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createClientTenant",
)
async def post_client_tenant(
    body: ClientTenantCreateRequest,
    principal: Annotated[Principal, Depends(require_permission("tenant:write"))],
    session: RlsSession,
) -> ClientTenantResponse:
    """Create a Client Tenant within the authenticated Organization."""
    row = await create_client_tenant(session, actor=principal, name=body.name, slug=body.slug)
    return _to_client_tenant_dto(row)


@router.get(
    "/client-tenants",
    response_model=ClientTenantListResponse,
    operation_id="listClientTenants",
)
async def get_client_tenants(
    request: Request,
    principal: Annotated[Principal, Depends(require_permission("tenant:read"))],
    session: RlsSession,
) -> ClientTenantListResponse:
    """List Client Tenants visible to the caller."""
    rows = await list_client_tenants(
        session,
        principal=principal,
        redis_client=get_or_create_redis_client(request),
    )
    return ClientTenantListResponse(items=[_to_client_tenant_dto(row) for row in rows])


@router.get(
    "/client-tenants/{client_tenant_id}",
    response_model=ClientTenantResponse,
    operation_id="getClientTenant",
)
async def get_single_client_tenant(
    request: Request,
    client_tenant_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("tenant:read"))],
    session: RlsSession,
) -> ClientTenantResponse:
    """Retrieve a single Client Tenant by ID."""
    row = await get_client_tenant(
        session,
        principal=principal,
        client_tenant_id=client_tenant_id,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_client_tenant_dto(row)


@router.patch(
    "/client-tenants/{client_tenant_id}",
    response_model=ClientTenantResponse,
    operation_id="updateClientTenant",
)
async def patch_client_tenant(
    client_tenant_id: uuid.UUID,
    body: ClientTenantUpdateRequest,
    principal: Annotated[Principal, Depends(require_permission("tenant:write"))],
    session: RlsSession,
) -> ClientTenantResponse:
    """Update a Client Tenant."""
    row = await update_client_tenant(
        session,
        actor=principal,
        client_tenant_id=client_tenant_id,
        name=body.name,
        slug=body.slug,
        is_active=body.is_active,
    )
    return _to_client_tenant_dto(row)


@router.post(
    "/client-tenants/{client_tenant_id}/deactivate",
    response_model=ClientTenantResponse,
    operation_id="deactivateClientTenant",
)
async def post_deactivate_client_tenant(
    client_tenant_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("tenant:write"))],
    session: RlsSession,
) -> ClientTenantResponse:
    """Deactivate a Client Tenant."""
    row = await deactivate_client_tenant(
        session, actor=principal, client_tenant_id=client_tenant_id
    )
    return _to_client_tenant_dto(row)


@router.post(
    "/work-sites",
    response_model=WorkSiteResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createWorkSite",
)
async def post_work_site(
    request: Request,
    body: WorkSiteCreateRequest,
    principal: Annotated[Principal, Depends(require_permission("site:write"))],
    session: RlsSession,
) -> WorkSiteResponse:
    """Create a Work Site with a circular Geofence."""
    row = await create_work_site(
        session,
        actor=principal,
        client_tenant_id=body.client_tenant_id,
        name=body.name,
        address=body.address,
        timezone=body.timezone,
        latitude=body.latitude,
        longitude=body.longitude,
        radius_meters=body.radius_meters,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_work_site_dto(row)


@router.get(
    "/work-sites",
    response_model=WorkSiteListResponse,
    operation_id="listWorkSites",
)
async def get_work_sites(
    request: Request,
    principal: Annotated[Principal, Depends(require_permission("site:read"))],
    session: RlsSession,
    client_tenant_id: uuid.UUID | None = None,
) -> WorkSiteListResponse:
    """List Work Sites visible to the caller (scoped for Site Managers)."""
    rows = await list_work_sites(
        session,
        principal=principal,
        client_tenant_id=client_tenant_id,
        redis_client=get_or_create_redis_client(request),
    )
    return WorkSiteListResponse(items=[_to_work_site_dto(row) for row in rows])


@router.get(
    "/work-sites/{work_site_id}",
    response_model=WorkSiteResponse,
    operation_id="getWorkSite",
)
async def get_single_work_site(
    request: Request,
    work_site_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("site:read"))],
    session: RlsSession,
) -> WorkSiteResponse:
    """Retrieve a single Work Site by ID."""
    row = await get_work_site(
        session,
        principal=principal,
        work_site_id=work_site_id,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_work_site_dto(row)


@router.patch(
    "/work-sites/{work_site_id}",
    response_model=WorkSiteResponse,
    operation_id="updateWorkSite",
)
async def patch_work_site(
    request: Request,
    work_site_id: uuid.UUID,
    body: WorkSiteUpdateRequest,
    principal: Annotated[Principal, Depends(require_permission("site:write"))],
    session: RlsSession,
) -> WorkSiteResponse:
    """Update a Work Site and its circular Geofence."""
    row = await update_work_site(
        session,
        actor=principal,
        work_site_id=work_site_id,
        name=body.name,
        address=body.address,
        timezone=body.timezone,
        latitude=body.latitude,
        longitude=body.longitude,
        radius_meters=body.radius_meters,
        is_active=body.is_active,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_work_site_dto(row)
