"""Timesheets slice FastAPI endpoints for approvals, exception resolution, and Timesheet reads."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from shiftpulse_api.shared.problems import ProblemDetail
from shiftpulse_api.shared.redis import get_or_create_redis_client
from shiftpulse_api.slices.identity.deps import (
    RlsSession,
    require_any_permission,
    require_permission,
)
from shiftpulse_api.slices.identity.domain import Principal
from shiftpulse_api.slices.shifts.domain import ShiftStatus
from shiftpulse_api.slices.timesheets.domain import TimesheetStatus
from shiftpulse_api.slices.timesheets.handlers import (
    approve_completed_shift,
    resolve_shift_exception,
)
from shiftpulse_api.slices.timesheets.models import Timesheet
from shiftpulse_api.slices.timesheets.queries import get_timesheet, list_timesheets


class ShiftApproveRequest(BaseModel):
    """Approve a COMPLETED Shift and its derived Timesheet with optimistic locking."""

    shift_version: int = Field(ge=1)
    timesheet_version: int | None = Field(default=None, ge=1)
    unpaid_break_minutes: int | None = Field(default=None, ge=0)
    resolution_note: str | None = Field(default=None, max_length=2000)


class ExceptionResolveRequest(BaseModel):
    """Resolve an EXCEPTION_REVIEW Shift and create/adjust its derived Timesheet."""

    shift_version: int = Field(ge=1)
    timesheet_version: int | None = Field(default=None, ge=1)
    worker_id: uuid.UUID | None = None
    check_in_at: datetime
    check_out_at: datetime
    unpaid_break_minutes: int = Field(default=0, ge=0)
    resolution_note: str = Field(min_length=1, max_length=2000)


class TimesheetResponse(BaseModel):
    """Canonical derived Timesheet DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    client_tenant_id: uuid.UUID
    work_site_id: uuid.UUID
    shift_id: uuid.UUID
    worker_id: uuid.UUID
    status: TimesheetStatus
    check_in_at: datetime
    check_out_at: datetime
    scheduled_minutes: int
    worked_minutes: int
    unpaid_break_minutes: int
    payable_minutes: int
    payable_hours: str
    pay_rate_cents: int
    gross_pay_cents: int
    currency: str
    resolution_note: str | None = None
    approved_by_user_id: uuid.UUID | None = None
    approved_at: datetime | None = None
    version: int
    created_at: datetime
    updated_at: datetime


class TimesheetListResponse(BaseModel):
    """List of Timesheets."""

    items: list[TimesheetResponse]


class ShiftApprovalResponse(BaseModel):
    """Combined Shift and Timesheet result returned after approval or exception resolution."""

    shift_id: uuid.UUID
    shift_status: ShiftStatus
    shift_version: int
    timesheet: TimesheetResponse


def _to_timesheet_dto(row: Timesheet) -> TimesheetResponse:
    return TimesheetResponse(
        id=row.id,
        org_id=row.org_id,
        client_tenant_id=row.client_tenant_id,
        work_site_id=row.work_site_id,
        shift_id=row.shift_id,
        worker_id=row.worker_id,
        status=row.status,
        check_in_at=row.check_in_at,
        check_out_at=row.check_out_at,
        scheduled_minutes=row.scheduled_minutes,
        worked_minutes=row.worked_minutes,
        unpaid_break_minutes=row.unpaid_break_minutes,
        payable_minutes=row.payable_minutes,
        payable_hours=f"{row.payable_hours:.2f}",
        pay_rate_cents=row.pay_rate_cents,
        gross_pay_cents=row.gross_pay_cents,
        currency=row.currency,
        resolution_note=row.resolution_note,
        approved_by_user_id=row.approved_by_user_id,
        approved_at=row.approved_at,
        version=row.version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


router = APIRouter(
    prefix="/api/v1",
    tags=["timesheets"],
    responses={
        401: {"model": ProblemDetail, "description": "Unauthorized"},
        403: {"model": ProblemDetail, "description": "Forbidden"},
        404: {"model": ProblemDetail, "description": "Not Found"},
        409: {"model": ProblemDetail, "description": "Conflict"},
        422: {"model": ProblemDetail, "description": "Validation Error"},
    },
)


@router.post(
    "/shifts/{shift_id}/approve",
    response_model=ShiftApprovalResponse,
    operation_id="approveShift",
)
async def post_approve_shift(
    request: Request,
    shift_id: uuid.UUID,
    body: ShiftApproveRequest,
    principal: Annotated[
        Principal, Depends(require_any_permission("timesheet:approve", "exception:resolve"))
    ],
    session: RlsSession,
) -> ShiftApprovalResponse:
    """Approve a COMPLETED Shift (`COMPLETED -> APPROVED`) and its derived Timesheet."""
    result = await approve_completed_shift(
        session,
        actor=principal,
        shift_id=shift_id,
        expected_shift_version=body.shift_version,
        expected_timesheet_version=body.timesheet_version,
        unpaid_break_minutes=body.unpaid_break_minutes,
        resolution_note=body.resolution_note,
        redis_client=get_or_create_redis_client(request),
    )
    return ShiftApprovalResponse(
        shift_id=result.shift.id,
        shift_status=result.shift.status,
        shift_version=result.shift.version,
        timesheet=_to_timesheet_dto(result.timesheet),
    )


@router.post(
    "/exceptions/{shift_id}/resolve",
    response_model=ShiftApprovalResponse,
    operation_id="resolveShiftException",
)
async def post_resolve_exception(
    request: Request,
    shift_id: uuid.UUID,
    body: ExceptionResolveRequest,
    principal: Annotated[Principal, Depends(require_permission("exception:resolve"))],
    session: RlsSession,
) -> ShiftApprovalResponse:
    """Resolve an EXCEPTION_REVIEW Shift (`EXCEPTION_REVIEW -> APPROVED`) and upsert Timesheet."""
    result = await resolve_shift_exception(
        session,
        actor=principal,
        shift_id=shift_id,
        expected_shift_version=body.shift_version,
        check_in_at=body.check_in_at,
        check_out_at=body.check_out_at,
        resolution_note=body.resolution_note,
        worker_id=body.worker_id,
        expected_timesheet_version=body.timesheet_version,
        unpaid_break_minutes=body.unpaid_break_minutes,
        redis_client=get_or_create_redis_client(request),
    )
    return ShiftApprovalResponse(
        shift_id=result.shift.id,
        shift_status=result.shift.status,
        shift_version=result.shift.version,
        timesheet=_to_timesheet_dto(result.timesheet),
    )


@router.get(
    "/timesheets",
    response_model=TimesheetListResponse,
    operation_id="listTimesheets",
)
async def get_timesheets(
    request: Request,
    principal: Annotated[Principal, Depends(require_permission("timesheet:read"))],
    session: RlsSession,
    status_filter: TimesheetStatus | None = None,
    shift_id: uuid.UUID | None = None,
    worker_id: uuid.UUID | None = None,
    client_tenant_id: uuid.UUID | None = None,
    work_site_id: uuid.UUID | None = None,
) -> TimesheetListResponse:
    """List derived Timesheets visible to the caller."""
    rows = await list_timesheets(
        session,
        principal=principal,
        status=status_filter,
        shift_id=shift_id,
        worker_id=worker_id,
        client_tenant_id=client_tenant_id,
        work_site_id=work_site_id,
        redis_client=get_or_create_redis_client(request),
    )
    return TimesheetListResponse(items=[_to_timesheet_dto(r) for r in rows])


@router.get(
    "/timesheets/{timesheet_id}",
    response_model=TimesheetResponse,
    operation_id="getTimesheet",
)
async def get_single_timesheet(
    request: Request,
    timesheet_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("timesheet:read"))],
    session: RlsSession,
) -> TimesheetResponse:
    """Retrieve a single derived Timesheet by ID."""
    row = await get_timesheet(
        session,
        principal=principal,
        timesheet_id=timesheet_id,
        redis_client=get_or_create_redis_client(request),
    )
    return _to_timesheet_dto(row)
