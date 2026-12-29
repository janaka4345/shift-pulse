"""Write handlers owned by the attendance slice (device enrollment and idempotent batch sync)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.celery_app import enqueue_operational_task
from shiftpulse_api.shared.audit import record_audit_log
from shiftpulse_api.shared.events import build_ops_event, schedule_ops_event_after_commit
from shiftpulse_api.shared.problems import (
    ForbiddenError,
    NotFoundError,
    UnprocessableEntityError,
)
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.attendance.domain import (
    AttendanceEventType,
    ConflictReason,
    DeviceKeyError,
    DeviceKeyStorageMode,
    SyncResultStatus,
    SyncStatus,
    canonical_attendance_payload,
    evaluate_attendance_event,
    validate_device_key_storage_mode,
    validate_ec_p256_public_key_pem,
    verify_ec_p256_signature,
)
from shiftpulse_api.slices.attendance.models import AttendanceEvent, UserDevice
from shiftpulse_api.slices.identity.domain import Principal
from shiftpulse_api.slices.shifts.domain import ShiftStatus
from shiftpulse_api.slices.shifts.models import Shift
from shiftpulse_api.slices.tenancy.domain import Geofence
from shiftpulse_api.slices.tenancy.models import WorkSite
from shiftpulse_api.slices.timesheets.domain import (
    TimesheetStatus,
    calculate_timesheet_pay,
)
from shiftpulse_api.slices.timesheets.models import Timesheet


@dataclass(frozen=True, slots=True)
class AttendanceEventSubmission:
    """Validated input for a single offline/online Attendance Event in a sync batch."""

    event_id: uuid.UUID
    shift_id: uuid.UUID
    event_type: AttendanceEventType
    client_recorded_at: datetime
    monotonic_uptime_ms: int
    lat: float | None
    lng: float | None
    accuracy_meters: float | None
    biometric_verified: bool
    device_id: uuid.UUID
    signature: str
    exception_note: str | None = None
    is_online: bool = False


@dataclass(frozen=True, slots=True)
class AttendanceSyncOutcome:
    """Per-event result returned inside HTTP 200 OK `POST /api/v1/sync/attendance`."""

    event_id: uuid.UUID
    status: SyncResultStatus
    reasons: tuple[ConflictReason, ...]
    attendance_event_id: uuid.UUID
    shift_id: uuid.UUID
    shift_status: ShiftStatus
    client_recorded_at: datetime
    server_received_at: datetime
    timesheet_id: uuid.UUID | None
    client_tenant_id: uuid.UUID
    work_site_id: uuid.UUID


async def register_device(
    session: AsyncSession,
    *,
    actor: Principal,
    device_identifier: str,
    platform: str,
    public_key_pem: str,
    storage_mode: DeviceKeyStorageMode,
    allow_software_device_keys: bool,
) -> UserDevice:
    """Enroll or rotate a Worker's EC P-256 public key for a device."""
    try:
        validate_device_key_storage_mode(
            storage_mode, allow_software_device_keys=allow_software_device_keys
        )
    except DeviceKeyError as exc:
        raise ForbiddenError(detail=str(exc)) from exc

    try:
        validate_ec_p256_public_key_pem(public_key_pem)
    except DeviceKeyError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    existing = await session.scalar(
        select(UserDevice).where(
            UserDevice.user_id == actor.user_id,
            UserDevice.device_identifier == device_identifier,
        )
    )
    now = datetime.now(UTC)
    if existing is not None:
        existing.platform = platform
        existing.public_key_pem = public_key_pem
        existing.storage_mode = storage_mode.value
        existing.is_active = True
        existing.revoked_at = None
        existing.enrolled_at = now
        device = existing
    else:
        device = UserDevice(
            id=generate_uuid7(),
            org_id=actor.org_id,
            user_id=actor.user_id,
            device_identifier=device_identifier,
            platform=platform,
            public_key_pem=public_key_pem,
            storage_mode=storage_mode.value,
            is_active=True,
            enrolled_at=now,
        )
        session.add(device)

    await session.flush()
    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="device.registered",
        resource_type="user_device",
        resource_id=device.id,
        payload={
            "device_identifier": device_identifier,
            "platform": platform,
            "storage_mode": storage_mode.value,
        },
    )
    return device


def _dispatch_celery_task(task_name: str, queue: str, kwargs: dict[str, object]) -> None:
    enqueue_operational_task(task_name, queue=queue, kwargs=kwargs)


async def _build_duplicate_outcome(
    session: AsyncSession,
    *,
    actor: Principal,
    existing_event: AttendanceEvent,
) -> AttendanceSyncOutcome:
    if existing_event.worker_id != actor.user_id:
        raise ForbiddenError(detail="Attendance event ID belongs to another Worker.")
    existing_shift = await session.scalar(
        select(Shift).where(Shift.id == existing_event.shift_id)
    )
    if existing_shift is None:
        raise NotFoundError(detail=f"Shift '{existing_event.shift_id}' not found.")
    existing_ts = await session.scalar(
        select(Timesheet).where(
            Timesheet.shift_id == existing_shift.id,
            Timesheet.worker_id == actor.user_id,
        )
    )
    return AttendanceSyncOutcome(
        event_id=existing_event.event_id,
        status=SyncResultStatus.DUPLICATE,
        reasons=tuple(ConflictReason(r) for r in existing_event.conflict_reasons),
        attendance_event_id=existing_event.id,
        shift_id=existing_shift.id,
        shift_status=existing_shift.status,
        client_recorded_at=existing_event.client_recorded_at,
        server_received_at=existing_event.server_received_at,
        timesheet_id=existing_ts.id if existing_ts is not None else None,
        client_tenant_id=existing_shift.client_tenant_id,
        work_site_id=existing_shift.work_site_id,
    )


async def _materialize_timesheet_for_checkout(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    shift: Shift,
    worker_id: uuid.UUID,
    check_out_at: datetime,
) -> Timesheet:
    """Create or update the derived Timesheet for a cleanly completed Shift."""
    first_check_in = await session.scalar(
        select(AttendanceEvent)
        .where(
            AttendanceEvent.shift_id == shift.id,
            AttendanceEvent.worker_id == worker_id,
            AttendanceEvent.event_type == AttendanceEventType.CHECK_IN,
            AttendanceEvent.sync_status == SyncStatus.ACCEPTED,
        )
        .order_by(AttendanceEvent.client_recorded_at.asc())
        .limit(1)
    )
    check_in_at = (
        first_check_in.client_recorded_at if first_check_in is not None else shift.starts_at
    )
    if check_out_at < check_in_at:
        check_in_at = check_out_at

    calc = calculate_timesheet_pay(
        scheduled_start=shift.starts_at,
        scheduled_end=shift.ends_at,
        actual_check_in=check_in_at,
        actual_check_out=check_out_at,
        pay_rate_cents=shift.pay_rate_cents,
    )

    existing = await session.scalar(
        select(Timesheet)
        .where(
            Timesheet.shift_id == shift.id,
            Timesheet.worker_id == worker_id,
        )
        .with_for_update()
    )
    now = datetime.now(UTC)
    if existing is not None:
        existing.check_in_at = check_in_at
        existing.check_out_at = check_out_at
        existing.scheduled_minutes = calc.scheduled_minutes
        existing.worked_minutes = calc.worked_minutes
        existing.payable_minutes = calc.payable_minutes
        existing.payable_hours = calc.payable_hours
        existing.pay_rate_cents = shift.pay_rate_cents
        existing.gross_pay_cents = calc.gross_pay_cents
        existing.version += 1
        existing.updated_at = now
        await session.flush()
        return existing

    timesheet = Timesheet(
        id=generate_uuid7(),
        org_id=org_id,
        client_tenant_id=shift.client_tenant_id,
        work_site_id=shift.work_site_id,
        shift_id=shift.id,
        worker_id=worker_id,
        status=TimesheetStatus.PENDING_APPROVAL,
        check_in_at=check_in_at,
        check_out_at=check_out_at,
        scheduled_minutes=calc.scheduled_minutes,
        worked_minutes=calc.worked_minutes,
        unpaid_break_minutes=0,
        payable_minutes=calc.payable_minutes,
        payable_hours=calc.payable_hours,
        pay_rate_cents=shift.pay_rate_cents,
        gross_pay_cents=calc.gross_pay_cents,
        currency=shift.currency,
        version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(timesheet)
    await session.flush()
    return timesheet


async def sync_attendance_batch(
    session: AsyncSession,
    *,
    actor: Principal,
    events: list[AttendanceEventSubmission],
    allow_software_device_keys: bool,
    redis_client: aioredis.Redis | None = None,
) -> list[AttendanceSyncOutcome]:
    """Verify signatures and process an idempotent batch of offline Attendance Events."""
    outcomes: list[AttendanceSyncOutcome] = []
    device_cache: dict[uuid.UUID, UserDevice] = {}

    for item in events:
        if item.client_recorded_at.tzinfo is None:
            raise UnprocessableEntityError(
                detail=f"Event '{item.event_id}' client_recorded_at must be timezone-aware."
            )

        # 1. Verify enrolled device & EC P-256 signature
        device = device_cache.get(item.device_id)
        if device is None:
            device = await session.scalar(
                select(UserDevice).where(
                    UserDevice.id == item.device_id,
                    UserDevice.user_id == actor.user_id,
                    UserDevice.is_active.is_(True),
                )
            )
            if device is None:
                raise ForbiddenError(
                    detail=f"Device '{item.device_id}' is not enrolled or active for this Worker."
                )
            try:
                validate_device_key_storage_mode(
                    DeviceKeyStorageMode(device.storage_mode),
                    allow_software_device_keys=allow_software_device_keys,
                )
            except (DeviceKeyError, ValueError) as exc:
                raise ForbiddenError(detail=str(exc)) from exc
            device_cache[item.device_id] = device

        payload_bytes = canonical_attendance_payload(
            event_id=item.event_id,
            shift_id=item.shift_id,
            event_type=item.event_type,
            client_recorded_at=item.client_recorded_at,
            monotonic_uptime_ms=item.monotonic_uptime_ms,
            lat=item.lat,
            lng=item.lng,
            accuracy_meters=item.accuracy_meters,
            biometric_verified=item.biometric_verified,
            device_id=item.device_id,
            exception_note=item.exception_note,
        )
        if not verify_ec_p256_signature(
            public_key_pem=device.public_key_pem,
            payload=payload_bytes,
            signature_b64=item.signature,
        ):
            raise ForbiddenError(
                detail=f"Invalid EC P-256 device signature for event '{item.event_id}'."
            )

        # 2. Idempotency check on UNIQUE (org_id, event_id)
        existing_event = await session.scalar(
            select(AttendanceEvent).where(AttendanceEvent.event_id == item.event_id)
        )
        if existing_event is not None:
            outcomes.append(
                await _build_duplicate_outcome(
                    session, actor=actor, existing_event=existing_event
                )
            )
            continue

        # 3. Lock target Shift and load Work Site Geofence
        shift = await session.scalar(
            select(Shift).where(Shift.id == item.shift_id).with_for_update()
        )
        if shift is None:
            raise NotFoundError(detail=f"Shift '{item.shift_id}' not found.")

        site = await session.scalar(select(WorkSite).where(WorkSite.id == shift.work_site_id))
        if site is None:
            raise NotFoundError(detail=f"Work Site '{shift.work_site_id}' not found.")

        accepted_check_in_at: datetime | None = None
        if item.event_type is AttendanceEventType.CHECK_OUT:
            prev_check_in = await session.scalar(
                select(AttendanceEvent)
                .where(
                    AttendanceEvent.shift_id == shift.id,
                    AttendanceEvent.worker_id == actor.user_id,
                    AttendanceEvent.event_type == AttendanceEventType.CHECK_IN,
                    AttendanceEvent.sync_status == SyncStatus.ACCEPTED,
                )
                .order_by(AttendanceEvent.client_recorded_at.asc())
                .limit(1)
            )
            if prev_check_in is not None:
                accepted_check_in_at = prev_check_in.client_recorded_at

        geofence = Geofence(
            latitude=site.latitude,
            longitude=site.longitude,
            radius_meters=site.radius_meters,
        )
        server_received_at = datetime.now(UTC)
        evaluation = evaluate_attendance_event(
            event_type=item.event_type,
            worker_id=actor.user_id,
            shift_status=shift.status,
            shift_assigned_worker_id=shift.assigned_worker_id,
            shift_starts_at=shift.starts_at,
            shift_ends_at=shift.ends_at,
            geofence=geofence,
            client_recorded_at=item.client_recorded_at,
            server_received_at=server_received_at,
            lat=item.lat,
            lng=item.lng,
            accuracy_meters=item.accuracy_meters,
            biometric_verified=item.biometric_verified,
            is_online_submission=item.is_online,
            accepted_check_in_at=accepted_check_in_at,
        )

        # 4. Persist immutable AttendanceEvent inside a savepoint to handle concurrent replays
        event_row = AttendanceEvent(
            id=generate_uuid7(),
            org_id=actor.org_id,
            event_id=item.event_id,
            shift_id=shift.id,
            worker_id=actor.user_id,
            device_id=device.id,
            event_type=item.event_type,
            sync_status=evaluation.sync_status,
            conflict_reasons=[r.value for r in evaluation.reasons],
            client_recorded_at=item.client_recorded_at,
            server_received_at=server_received_at,
            monotonic_uptime_ms=item.monotonic_uptime_ms,
            lat=item.lat,
            lng=item.lng,
            accuracy_meters=item.accuracy_meters,
            distance_meters=evaluation.distance_meters,
            biometric_verified=item.biometric_verified,
            signature=item.signature,
            exception_note=item.exception_note,
        )
        try:
            async with session.begin_nested():
                session.add(event_row)
                await session.flush()
        except IntegrityError:
            dup = await session.scalar(
                select(AttendanceEvent).where(AttendanceEvent.event_id == item.event_id)
            )
            if dup is None:
                raise
            outcomes.append(
                await _build_duplicate_outcome(session, actor=actor, existing_event=dup)
            )
            continue

        # 5. Apply non-destructive Shift transition & optional Timesheet derivation
        timesheet_id: uuid.UUID | None = None
        if (
            evaluation.target_shift_status is not None
            and shift.status != evaluation.target_shift_status
        ):
            shift.status = evaluation.target_shift_status
            shift.version += 1
            shift.updated_at = server_received_at
            await session.flush()

        if evaluation.should_materialize_timesheet:
            ts = await _materialize_timesheet_for_checkout(
                session,
                org_id=actor.org_id,
                shift=shift,
                worker_id=actor.user_id,
                check_out_at=item.client_recorded_at,
            )
            timesheet_id = ts.id

        result_status = (
            SyncResultStatus.ACCEPTED
            if evaluation.sync_status is SyncStatus.ACCEPTED
            else SyncResultStatus.CONFLICT_FLAGGED
        )
        await record_audit_log(
            session,
            org_id=actor.org_id,
            actor_user_id=actor.user_id,
            actor_role=actor.role.value,
            action=(
                "attendance.event_accepted"
                if result_status is SyncResultStatus.ACCEPTED
                else "attendance.event_conflict_flagged"
            ),
            resource_type="attendance_event",
            resource_id=event_row.id,
            payload={
                "event_id": str(item.event_id),
                "shift_id": str(shift.id),
                "event_type": item.event_type.value,
                "sync_status": evaluation.sync_status.value,
                "reasons": [r.value for r in evaluation.reasons],
                "shift_status": shift.status.value,
                "timesheet_id": str(timesheet_id) if timesheet_id else None,
            },
        )
        is_conflict = result_status is SyncResultStatus.CONFLICT_FLAGGED
        schedule_ops_event_after_commit(
            session,
            redis_client=redis_client,
            event=build_ops_event(
                org_id=actor.org_id,
                event_type="exception.flagged" if is_conflict else "attendance.synced",
                resource_type="attendance_event",
                resource_id=event_row.id,
                client_tenant_id=shift.client_tenant_id,
                work_site_id=shift.work_site_id,
                payload={
                    "shift_id": str(shift.id),
                    "attendance_event_id": str(event_row.id),
                    "attendance_event_type": item.event_type.value,
                    "shift_status": shift.status.value,
                    "reasons": [r.value for r in evaluation.reasons],
                    "timesheet_id": str(timesheet_id) if timesheet_id else None,
                },
            ),
            task_dispatcher=_dispatch_celery_task,
            celery_task_name=(
                "shiftpulse.notifications.dispatch_exception_alert"
                if is_conflict
                else "shiftpulse.ops.record_operational_event"
            ),
            celery_queue="notifications" if is_conflict else "default",
            celery_kwargs=(
                {
                    "org_id": str(actor.org_id),
                    "shift_id": str(shift.id),
                    "attendance_event_id": str(event_row.id),
                    "reasons": [r.value for r in evaluation.reasons],
                }
                if is_conflict
                else None
            ),
        )
        outcomes.append(
            AttendanceSyncOutcome(
                event_id=item.event_id,
                status=result_status,
                reasons=evaluation.reasons,
                attendance_event_id=event_row.id,
                shift_id=shift.id,
                shift_status=shift.status,
                client_recorded_at=event_row.client_recorded_at,
                server_received_at=event_row.server_received_at,
                timesheet_id=timesheet_id,
                client_tenant_id=shift.client_tenant_id,
                work_site_id=shift.work_site_id,
            )
        )

    return outcomes
