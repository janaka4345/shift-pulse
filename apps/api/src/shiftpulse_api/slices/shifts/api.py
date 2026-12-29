"""Shifts slice FastAPI endpoints for roster CRUD, transitions, and atomic claim."""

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
from shiftpulse_api.slices.shifts.domain import ShiftStatus
from shiftpulse_api.slices.shifts.handlers import (
    assign_shift,
    claim_shift_atomically,
    create_shift,
    publish_shift,
    update_shift,
)
from shiftpulse_api.slices.shifts.models import Shift
from shiftpulse_api.slices.shifts.queries import get_shift, list_shifts


class ShiftCreateRequest(BaseModel):
    """Create a DRAFT Shift at a Work Site."""

    work_site_id: uuid.UUID
    role_required: str = Field(min_length=1, max_length=120)
    starts_at: datetime
    ends_at: datetime
    pay_rate_cents: int = Field(ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=2000)


class ShiftUpdateRequest(BaseModel):
    """Update a Shift with mandatory optimistic concurrency version."""

    version: int = Field(ge=1)
    role_required: str | None = Field(default=None, min_length=1, max_length=120)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    pay_rate_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=2000)


class ShiftPublishRequest(BaseModel):
    """Publish a DRAFT Shift to PUBLISHED with optimistic concurrency version."""

    version: int = Field(ge=1)


class ShiftAssignRequest(BaseModel):
    """Directly assign a DRAFT or PUBLISHED Shift to a Worker with optimistic version."""

    version: int = Field(ge=1)
    worker_id: uuid.UUID


class ShiftResponse(BaseModel):
    """Canonical Shift DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    client_tenant_id: uuid.UUID
    work_site_id: uuid.UUID
    assigned_worker_id: uuid.UUID | None = None
    status: ShiftStatus
    role_required: str
    starts_at: datetime
    ends_at: datetime
    pay_rate_cents: int
    currency: str
    notes: str | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class ShiftListResponse(BaseModel):
    """List of Shifts."""

    items: list[ShiftResponse]


def _to_shift_dto(row: Shift) -> ShiftResponse:
    return ShiftResponse(
        id=row.id,
        org_id=row.org_id,
        client_tenant_id=row.client_tenant_id,
        work_site_id=row.work_site_id,
        assigned_worker_id=row.assigned_worker_id,
        status=row.status,
        role_required=row.role_required,
        starts_at=row.starts_at,
        ends_at=row.ends_at,
        pay_rate_cents=row.pay_rate_cents,
        currency=row.currency,
        notes=row.notes,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


router = APIRouter(
    prefix="/api/v1",
    tags=["shifts"],
    responses={
        401: {"model": ProblemDetail, "description": "Unauthorized"},
        403: {"model": ProblemDetail, "description": "Forbidden"},
        404: {"model": ProblemDetail, "description": "Not Found"},
        409: {"model": ProblemDetail, "description": "Conflict"},
        422: {"model": ProblemDetail, "description": "Validation Error"},
    },
)


@router.post(
    "/shifts",
    response_model=ShiftResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createShift",
)
async def post_shift(
    request: Request,
    body: ShiftCreateRequest,
    principal: Annotated[Principal, Depends(require_permission("shift:write"))],
    session: RlsSession,
) -> ShiftResponse:
    """Create a DRAFT Shift at a Work Site."""
    row = await create_shift(
        session,
        actor=principal,
        work_site_id=body.work_site_id,
        role_required=body.role_required,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        pay_rate_cents=body.pay_rate_cents,
        currency=body.currency,
        notes=body.notes,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_shift_dto(row)


@router.get(
    "/shifts",
    response_model=ShiftListResponse,
    operation_id="listShifts",
)
async def get_shifts(
    request: Request,
    principal: Annotated[Principal, Depends(require_permission("shift:read"))],
    session: RlsSession,
    status_filter: ShiftStatus | None = None,
    work_site_id: uuid.UUID | None = None,
    client_tenant_id: uuid.UUID | None = None,
) -> ShiftListResponse:
    """List Shifts visible to the caller (scoped for Site Managers and Workers)."""
    rows = await list_shifts(
        session,
        principal=principal,
        status=status_filter,
        work_site_id=work_site_id,
        client_tenant_id=client_tenant_id,
        redis_client=get_or_create_redis_client(request),
    )
    return ShiftListResponse(items=[_to_shift_dto(row) for row in rows])


@router.get(
    "/shifts/{shift_id}",
    response_model=ShiftResponse,
    operation_id="getShift",
)
async def get_single_shift(
    request: Request,
    shift_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("shift:read"))],
    session: RlsSession,
) -> ShiftResponse:
    """Retrieve a single Shift by ID."""
    row = await get_shift(
        session,
        principal=principal,
        shift_id=shift_id,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_shift_dto(row)


@router.patch(
    "/shifts/{shift_id}",
    response_model=ShiftResponse,
    operation_id="updateShift",
)
async def patch_shift(
    request: Request,
    shift_id: uuid.UUID,
    body: ShiftUpdateRequest,
    principal: Annotated[Principal, Depends(require_permission("shift:write"))],
    session: RlsSession,
) -> ShiftResponse:
    """Update a Shift with optimistic version conflict checking."""
    row = await update_shift(
        session,
        actor=principal,
        shift_id=shift_id,
        expected_version=body.version,
        role_required=body.role_required,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        pay_rate_cents=body.pay_rate_cents,
        currency=body.currency,
        notes=body.notes,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_shift_dto(row)


@router.post(
    "/shifts/{shift_id}/publish",
    response_model=ShiftResponse,
    operation_id="publishShift",
)
async def post_publish_shift(
    request: Request,
    shift_id: uuid.UUID,
    body: ShiftPublishRequest,
    principal: Annotated[Principal, Depends(require_permission("shift:write"))],
    session: RlsSession,
) -> ShiftResponse:
    """Publish a DRAFT Shift to PUBLISHED."""
    row = await publish_shift(
        session,
        actor=principal,
        shift_id=shift_id,
        expected_version=body.version,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_shift_dto(row)


@router.post(
    "/shifts/{shift_id}/assign",
    response_model=ShiftResponse,
    operation_id="assignShift",
)
async def post_assign_shift(
    request: Request,
    shift_id: uuid.UUID,
    body: ShiftAssignRequest,
    principal: Annotated[Principal, Depends(require_permission("shift:write"))],
    session: RlsSession,
) -> ShiftResponse:
    """Directly assign a DRAFT or PUBLISHED Shift to a Worker."""
    row = await assign_shift(
        session,
        actor=principal,
        shift_id=shift_id,
        worker_id=body.worker_id,
        expected_version=body.version,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_shift_dto(row)


@router.post(
    "/shifts/{shift_id}/claim",
    response_model=ShiftResponse,
    operation_id="claimShift",
)
async def post_claim_shift(
    request: Request,
    shift_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("shift:claim"))],
    session: RlsSession,
) -> ShiftResponse:
    """Atomically claim a PUBLISHED Shift for the authenticated Worker."""
    row = await claim_shift_atomically(
        session,
        actor=principal,
        shift_id=shift_id,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_shift_dto(row)
