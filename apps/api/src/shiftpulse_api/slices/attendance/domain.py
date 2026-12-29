"""Pure-Python Attendance domain: EC P-256 verification and non-blocking exception rules."""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from shiftpulse_api.slices.shifts.domain import ShiftStatus
from shiftpulse_api.slices.tenancy.domain import Geofence, haversine_distance_meters

MAX_GPS_ACCURACY_METERS = 100.0
CHECK_IN_EARLY_BOUND_MINUTES = 60
CHECK_OUT_LATE_BOUND_MINUTES = 120
ONLINE_CLOCK_SKEW_MAX_SECONDS = 300


class AttendanceEventType(StrEnum):
    """Canonical immutable Attendance Event types."""

    CHECK_IN = "CHECK_IN"
    CHECK_OUT = "CHECK_OUT"


class SyncStatus(StrEnum):
    """Persisted sync classification on `attendance_events`."""

    ACCEPTED = "ACCEPTED"
    CONFLICT = "CONFLICT"


class SyncResultStatus(StrEnum):
    """Per-event HTTP 200 acknowledgement status returned by `POST /v1/sync/attendance`."""

    ACCEPTED = "accepted"
    DUPLICATE = "duplicate"
    CONFLICT_FLAGGED = "conflict_flagged"


class ConflictReason(StrEnum):
    """Machine-readable reasons that route an Attendance Event into Exception Review."""

    GEOFENCE_OUT_OF_RANGE = "geofence_out_of_range"
    GPS_UNAVAILABLE = "gps_unavailable"
    GPS_POOR_ACCURACY = "gps_poor_accuracy"
    CLOCK_SKEW_OUT_OF_WINDOW = "clock_skew_out_of_window"
    CLOCK_SKEW_ONLINE_DRIFT = "clock_skew_online_drift"
    SHIFT_REASSIGNED = "shift_reassigned"
    SHIFT_ALREADY_COMPLETED = "shift_already_completed"
    SHIFT_ALREADY_APPROVED = "shift_already_approved"
    SHIFT_INVALID_STATE = "shift_invalid_state"
    BIOMETRIC_NOT_VERIFIED = "biometric_not_verified"


class DeviceKeyStorageMode(StrEnum):
    """Key storage attestation mode for enrolled EC P-256 device keys."""

    HARDWARE = "hardware"
    SOFTWARE_TEST = "software_test"


class DeviceKeyError(ValueError):
    """Raised when an enrolled EC P-256 device public key or storage mode is invalid."""


def validate_device_key_storage_mode(
    storage_mode: DeviceKeyStorageMode,
    *,
    allow_software_device_keys: bool,
) -> None:
    """Enforce hardware-only device keys unless software-key mode is explicitly enabled."""
    if storage_mode is DeviceKeyStorageMode.SOFTWARE_TEST and not allow_software_device_keys:
        raise DeviceKeyError(
            "Device key storage mode 'software_test' is forbidden unless "
            "ALLOW_SOFTWARE_DEVICE_KEYS=true in a non-production environment."
        )


def validate_ec_p256_public_key_pem(public_key_pem: str) -> None:
    """Validate that `public_key_pem` is a PEM-encoded EC P-256 (SECP256R1) public key."""
    try:
        key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    except Exception as exc:
        raise DeviceKeyError("Invalid PEM-encoded public key.") from exc

    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise DeviceKeyError("Device public key must be an EC P-256 (SECP256R1) key.")


def _normalize_utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("Timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def canonical_attendance_payload(
    *,
    event_id: uuid.UUID,
    shift_id: uuid.UUID,
    event_type: AttendanceEventType,
    client_recorded_at: datetime,
    monotonic_uptime_ms: int,
    lat: float | None,
    lng: float | None,
    accuracy_meters: float | None,
    biometric_verified: bool,
    device_id: uuid.UUID,
    exception_note: str | None = None,
) -> bytes:
    """Build deterministic UTF-8 canonical JSON bytes signed by the mobile device key."""
    body = {
        "accuracy_meters": accuracy_meters,
        "biometric_verified": biometric_verified,
        "client_recorded_at": _normalize_utc_iso(client_recorded_at),
        "device_id": str(device_id),
        "event_id": str(event_id),
        "event_type": event_type.value,
        "exception_note": exception_note,
        "lat": lat,
        "lng": lng,
        "monotonic_uptime_ms": monotonic_uptime_ms,
        "shift_id": str(shift_id),
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_ec_p256_payload(*, private_key_pem: str, payload: bytes) -> str:
    """Sign `payload` with an EC P-256 private key PEM and return base64 DER signature."""
    key = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise DeviceKeyError("Signing key must be an EC P-256 (SECP256R1) private key.")
    raw_sig = key.sign(payload, ec.ECDSA(hashes.SHA256()))
    return base64.b64encode(raw_sig).decode("ascii")


def verify_ec_p256_signature(
    *,
    public_key_pem: str,
    payload: bytes,
    signature_b64: str,
) -> bool:
    """Verify a base64-encoded ECDSA-SHA256 signature against an EC P-256 public key PEM."""
    try:
        key = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            return False
        signature = base64.b64decode(signature_b64, validate=True)
        key.verify(signature, payload, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


@dataclass(frozen=True, slots=True)
class AttendanceEvaluation:
    """Result of pure-Python non-blocking attendance evaluation."""

    sync_status: SyncStatus
    reasons: tuple[ConflictReason, ...]
    distance_meters: float | None
    target_shift_status: ShiftStatus | None
    should_materialize_timesheet: bool


_TERMINAL_OR_LOCKED_STATUSES = frozenset(
    {ShiftStatus.APPROVED, ShiftStatus.LOCKED_FOR_PAYROLL}
)


def evaluate_attendance_event(
    *,
    event_type: AttendanceEventType,
    worker_id: uuid.UUID,
    shift_status: ShiftStatus,
    shift_assigned_worker_id: uuid.UUID | None,
    shift_starts_at: datetime,
    shift_ends_at: datetime,
    geofence: Geofence,
    client_recorded_at: datetime,
    server_received_at: datetime,
    lat: float | None,
    lng: float | None,
    accuracy_meters: float | None,
    biometric_verified: bool,
    is_online_submission: bool = False,
    accepted_check_in_at: datetime | None = None,
) -> AttendanceEvaluation:
    """Evaluate geofence, GPS, clock-skew, and shift-state rules without hard-blocking.

    Violations never overwrite a Shift that was already reassigned, completed, or approved;
    for live Shifts assigned to this Worker, violations route the Shift into EXCEPTION_REVIEW.
    """
    if (
        shift_starts_at.tzinfo is None
        or shift_ends_at.tzinfo is None
        or client_recorded_at.tzinfo is None
        or server_received_at.tzinfo is None
    ):
        raise ValueError("All attendance and shift timestamps must be timezone-aware.")

    reasons: list[ConflictReason] = []
    preserve_live_shift = False

    # 1. Assignment & Shift lifecycle conflicts (never overwrite reassigned/completed/approved)
    if shift_assigned_worker_id != worker_id:
        reasons.append(ConflictReason.SHIFT_REASSIGNED)
        preserve_live_shift = True
    elif shift_status in _TERMINAL_OR_LOCKED_STATUSES:
        reasons.append(ConflictReason.SHIFT_ALREADY_APPROVED)
        preserve_live_shift = True
    elif shift_status is ShiftStatus.COMPLETED:
        reasons.append(ConflictReason.SHIFT_ALREADY_COMPLETED)
        preserve_live_shift = True
    else:
        expected_status = (
            ShiftStatus.ASSIGNED
            if event_type is AttendanceEventType.CHECK_IN
            else ShiftStatus.IN_PROGRESS
        )
        if shift_status is not expected_status:
            reasons.append(ConflictReason.SHIFT_INVALID_STATE)

    # 2. Biometric confirmation check
    if not biometric_verified:
        reasons.append(ConflictReason.BIOMETRIC_NOT_VERIFIED)

    # 3. GPS availability, accuracy, and Haversine geofence check
    distance_meters: float | None = None
    if lat is None or lng is None:
        reasons.append(ConflictReason.GPS_UNAVAILABLE)
    else:
        if accuracy_meters is None or accuracy_meters > MAX_GPS_ACCURACY_METERS:
            reasons.append(ConflictReason.GPS_POOR_ACCURACY)
        distance_meters = haversine_distance_meters(
            geofence.latitude, geofence.longitude, lat, lng
        )
        if distance_meters > geofence.radius_meters:
            reasons.append(ConflictReason.GEOFENCE_OUT_OF_RANGE)

    # 4. Clock-skew bounds: [shift.start - 60m, shift.end + 120m], check-out >= check-in,
    #    and online skew > 5 min
    earliest_allowed = shift_starts_at - timedelta(minutes=CHECK_IN_EARLY_BOUND_MINUTES)
    latest_allowed = shift_ends_at + timedelta(minutes=CHECK_OUT_LATE_BOUND_MINUTES)
    if client_recorded_at < earliest_allowed or client_recorded_at > latest_allowed:
        reasons.append(ConflictReason.CLOCK_SKEW_OUT_OF_WINDOW)
    elif (
        event_type is AttendanceEventType.CHECK_OUT
        and accepted_check_in_at is not None
        and client_recorded_at < accepted_check_in_at
    ):
        reasons.append(ConflictReason.CLOCK_SKEW_OUT_OF_WINDOW)

    clock_delta_seconds = (client_recorded_at - server_received_at).total_seconds()
    if clock_delta_seconds > ONLINE_CLOCK_SKEW_MAX_SECONDS or (
        is_online_submission and abs(clock_delta_seconds) > ONLINE_CLOCK_SKEW_MAX_SECONDS
    ):
        reasons.append(ConflictReason.CLOCK_SKEW_ONLINE_DRIFT)

    if reasons:
        target_status = None if preserve_live_shift else ShiftStatus.EXCEPTION_REVIEW
        return AttendanceEvaluation(
            sync_status=SyncStatus.CONFLICT,
            reasons=tuple(reasons),
            distance_meters=distance_meters,
            target_shift_status=target_status,
            should_materialize_timesheet=False,
        )

    if event_type is AttendanceEventType.CHECK_IN:
        return AttendanceEvaluation(
            sync_status=SyncStatus.ACCEPTED,
            reasons=(),
            distance_meters=distance_meters,
            target_shift_status=ShiftStatus.IN_PROGRESS,
            should_materialize_timesheet=False,
        )

    return AttendanceEvaluation(
        sync_status=SyncStatus.ACCEPTED,
        reasons=(),
        distance_meters=distance_meters,
        target_shift_status=ShiftStatus.COMPLETED,
        should_materialize_timesheet=True,
    )
