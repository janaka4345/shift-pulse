"""Attendance slice FastAPI endpoints for device enrollment and offline attendance sync."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field

from shiftpulse_api.shared.problems import ProblemDetail
from shiftpulse_api.shared.redis import get_or_create_redis_client
from shiftpulse_api.slices.attendance.domain import (
    AttendanceEventType,
    ConflictReason,
    DeviceKeyStorageMode,
    SyncResultStatus,
    SyncStatus,
)
from shiftpulse_api.slices.attendance.handlers import (
    AttendanceEventSubmission,
    register_device,
    sync_attendance_batch,
)
from shiftpulse_api.slices.attendance.models import AttendanceEvent, UserDevice
from shiftpulse_api.slices.attendance.queries import list_attendance_events
from shiftpulse_api.slices.identity.deps import RlsSession, require_permission
from shiftpulse_api.slices.identity.domain import Principal
from shiftpulse_api.slices.shifts.domain import ShiftStatus


class DeviceRegisterRequest(BaseModel):
    """Enroll or rotate a Worker's EC P-256 public key for a mobile device."""

    device_identifier: str = Field(min_length=1, max_length=128)
    platform: str = Field(min_length=1, max_length=32)
    public_key_pem: str = Field(min_length=32, max_length=4096)
    storage_mode: DeviceKeyStorageMode = DeviceKeyStorageMode.HARDWARE


class DeviceResponse(BaseModel):
    """Enrolled Worker device key DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    device_identifier: str
    platform: str
    storage_mode: DeviceKeyStorageMode
    is_active: bool
    enrolled_at: datetime


class AttendanceEventInput(BaseModel):
    """Single signed Attendance Event in an offline/online sync batch."""

    event_id: uuid.UUID
    shift_id: uuid.UUID
    event_type: AttendanceEventType
    client_recorded_at: datetime
    monotonic_uptime_ms: int = Field(ge=0)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy_meters: float | None = Field(default=None, ge=0.0)
    biometric_verified: bool
    device_id: uuid.UUID
    signature: str = Field(min_length=1, max_length=2048)
    exception_note: str | None = Field(default=None, max_length=1000)
    is_online: bool = False


class AttendanceSyncBatchRequest(BaseModel):
    """Batch of offline/online Attendance Events."""

    events: list[AttendanceEventInput] = Field(min_length=1, max_length=100)


class AttendanceSyncEventResult(BaseModel):
    """Per-event HTTP 200 OK acknowledgement for mobile outbox reconciliation."""

    event_id: uuid.UUID
    status: SyncResultStatus
    reasons: list[ConflictReason]
    attendance_event_id: uuid.UUID
    shift_id: uuid.UUID
    shift_status: ShiftStatus
    client_recorded_at: datetime
    server_received_at: datetime
    timesheet_id: uuid.UUID | None = None


class AttendanceSyncBatchResponse(BaseModel):
    """Batch response always returned with HTTP 200 OK."""

    results: list[AttendanceSyncEventResult]


class AttendanceEventResponse(BaseModel):
    """Persisted immutable Attendance Event DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    event_id: uuid.UUID
    shift_id: uuid.UUID
    worker_id: uuid.UUID
    device_id: uuid.UUID
    event_type: AttendanceEventType
    sync_status: SyncStatus
    conflict_reasons: list[ConflictReason]
    client_recorded_at: datetime
    server_received_at: datetime
    monotonic_uptime_ms: int
    lat: float | None = None
    lng: float | None = None
    accuracy_meters: float | None = None
    distance_meters: float | None = None
    biometric_verified: bool
    exception_note: str | None = None


class AttendanceEventListResponse(BaseModel):
    """List of Attendance Events."""

    items: list[AttendanceEventResponse]


def _to_device_dto(row: UserDevice) -> DeviceResponse:
    return DeviceResponse(
        id=row.id,
        org_id=row.org_id,
        user_id=row.user_id,
        device_identifier=row.device_identifier,
        platform=row.platform,
        storage_mode=DeviceKeyStorageMode(row.storage_mode),
        is_active=row.is_active,
        enrolled_at=row.enrolled_at,
    )


def _to_event_dto(row: AttendanceEvent) -> AttendanceEventResponse:
    return AttendanceEventResponse(
        id=row.id,
        org_id=row.org_id,
        event_id=row.event_id,
        shift_id=row.shift_id,
        worker_id=row.worker_id,
        device_id=row.device_id,
        event_type=row.event_type,
        sync_status=row.sync_status,
        conflict_reasons=[ConflictReason(r) for r in row.conflict_reasons],
        client_recorded_at=row.client_recorded_at,
        server_received_at=row.server_received_at,
        monotonic_uptime_ms=row.monotonic_uptime_ms,
        lat=row.lat,
        lng=row.lng,
        accuracy_meters=row.accuracy_meters,
        distance_meters=row.distance_meters,
        biometric_verified=row.biometric_verified,
        exception_note=row.exception_note,
    )


router = APIRouter(
    prefix="/api/v1",
    tags=["attendance"],
    responses={
        401: {"model": ProblemDetail, "description": "Unauthorized"},
        403: {"model": ProblemDetail, "description": "Forbidden"},
        404: {"model": ProblemDetail, "description": "Not Found"},
        422: {"model": ProblemDetail, "description": "Validation Error"},
    },
)


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="registerDevice",
)
async def post_device(
    request: Request,
    body: DeviceRegisterRequest,
    principal: Annotated[Principal, Depends(require_permission("attendance:write"))],
    session: RlsSession,
) -> DeviceResponse:
    """Enroll a Worker's EC P-256 public key for a mobile device."""
    allow_sw: bool = bool(request.app.state.settings.allow_software_device_keys)
    row = await register_device(
        session,
        actor=principal,
        device_identifier=body.device_identifier,
        platform=body.platform,
        public_key_pem=body.public_key_pem,
        storage_mode=body.storage_mode,
        allow_software_device_keys=allow_sw,
    )
    return _to_device_dto(row)


@router.post(
    "/sync/attendance",
    response_model=AttendanceSyncBatchResponse,
    status_code=status.HTTP_200_OK,
    operation_id="syncAttendanceBatch",
)
async def post_sync_attendance(
    request: Request,
    body: AttendanceSyncBatchRequest,
    principal: Annotated[Principal, Depends(require_permission("attendance:write"))],
    session: RlsSession,
) -> AttendanceSyncBatchResponse:
    """Submit an idempotent batch of signed offline/online Attendance Events."""
    allow_sw: bool = bool(request.app.state.settings.allow_software_device_keys)
    submissions = [
        AttendanceEventSubmission(
            event_id=ev.event_id,
            shift_id=ev.shift_id,
            event_type=ev.event_type,
            client_recorded_at=ev.client_recorded_at,
            monotonic_uptime_ms=ev.monotonic_uptime_ms,
            lat=ev.lat,
            lng=ev.lng,
            accuracy_meters=ev.accuracy_meters,
            biometric_verified=ev.biometric_verified,
            device_id=ev.device_id,
            signature=ev.signature,
            exception_note=ev.exception_note,
            is_online=ev.is_online,
        )
        for ev in body.events
    ]
    outcomes = await sync_attendance_batch(
        session,
        actor=principal,
        events=submissions,
        allow_software_device_keys=allow_sw,
        redis_client=get_or_create_redis_client(request),
    )
    return AttendanceSyncBatchResponse(
        results=[
            AttendanceSyncEventResult(
                event_id=o.event_id,
                status=o.status,
                reasons=list(o.reasons),
                attendance_event_id=o.attendance_event_id,
                shift_id=o.shift_id,
                shift_status=o.shift_status,
                client_recorded_at=o.client_recorded_at,
                server_received_at=o.server_received_at,
                timesheet_id=o.timesheet_id,
            )
            for o in outcomes
        ]
    )


@router.get(
    "/attendance/events",
    response_model=AttendanceEventListResponse,
    operation_id="listAttendanceEvents",
)
async def get_attendance_events(
    request: Request,
    principal: Annotated[Principal, Depends(require_permission("attendance:read"))],
    session: RlsSession,
    shift_id: uuid.UUID | None = None,
    worker_id: uuid.UUID | None = None,
    sync_status: SyncStatus | None = None,
) -> AttendanceEventListResponse:
    """List immutable Attendance Events visible to the caller."""
    rows = await list_attendance_events(
        session,
        principal=principal,
        shift_id=shift_id,
        worker_id=worker_id,
        sync_status=sync_status,
        redis_client=get_or_create_redis_client(request),
    )
    return AttendanceEventListResponse(items=[_to_event_dto(r) for r in rows])
