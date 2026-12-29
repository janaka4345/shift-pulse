"""Pure-Python unit tests for attendance geofence/clock-skew/crypto and timesheet pay math."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from shiftpulse_api.slices.attendance.domain import (
    AttendanceEventType,
    ConflictReason,
    DeviceKeyStorageMode,
    SyncStatus,
    canonical_attendance_payload,
    evaluate_attendance_event,
    sign_ec_p256_payload,
    validate_device_key_storage_mode,
    validate_ec_p256_public_key_pem,
    verify_ec_p256_signature,
)
from shiftpulse_api.slices.shifts.domain import ShiftStatus
from shiftpulse_api.slices.tenancy.domain import Geofence
from shiftpulse_api.slices.timesheets.domain import (
    TimesheetDomainError,
    TimesheetVersionConflictError,
    calculate_timesheet_pay,
    check_timesheet_version,
)


def _generate_ec_p256_keypair() -> tuple[str, str]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return private_pem, public_pem


def test_ec_p256_key_validation_signing_and_tamper_detection() -> None:
    private_pem, public_pem = _generate_ec_p256_keypair()
    validate_ec_p256_public_key_pem(public_pem)

    event_id = uuid.uuid4()
    shift_id = uuid.uuid4()
    device_id = uuid.uuid4()
    recorded_at = datetime(2026, 12, 29, 9, 0, 0, tzinfo=UTC)

    payload = canonical_attendance_payload(
        event_id=event_id,
        shift_id=shift_id,
        event_type=AttendanceEventType.CHECK_IN,
        client_recorded_at=recorded_at,
        monotonic_uptime_ms=123456,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=12.5,
        biometric_verified=True,
        device_id=device_id,
        exception_note=None,
    )
    signature = sign_ec_p256_payload(private_key_pem=private_pem, payload=payload)

    assert verify_ec_p256_signature(
        public_key_pem=public_pem, payload=payload, signature_b64=signature
    )

    tampered = canonical_attendance_payload(
        event_id=event_id,
        shift_id=shift_id,
        event_type=AttendanceEventType.CHECK_IN,
        client_recorded_at=recorded_at + timedelta(minutes=1),
        monotonic_uptime_ms=123456,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=12.5,
        biometric_verified=True,
        device_id=device_id,
        exception_note=None,
    )
    assert not verify_ec_p256_signature(
        public_key_pem=public_pem, payload=tampered, signature_b64=signature
    )
    assert not verify_ec_p256_signature(
        public_key_pem=public_pem, payload=payload, signature_b64="not-valid-base64!!!"
    )


def test_software_device_key_mode_rejected_when_disallowed() -> None:
    validate_device_key_storage_mode(
        DeviceKeyStorageMode.HARDWARE, allow_software_device_keys=False
    )
    validate_device_key_storage_mode(
        DeviceKeyStorageMode.SOFTWARE_TEST, allow_software_device_keys=True
    )
    with pytest.raises(ValueError, match="software_test"):
        validate_device_key_storage_mode(
            DeviceKeyStorageMode.SOFTWARE_TEST, allow_software_device_keys=False
        )


def test_clean_check_in_and_check_out_transitions() -> None:
    worker_id = uuid.uuid4()
    geofence = Geofence(latitude=37.7749, longitude=-122.4194, radius_meters=150)
    starts_at = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
    ends_at = datetime(2026, 12, 29, 17, 0, tzinfo=UTC)

    check_in = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_id,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at - timedelta(minutes=5),
        server_received_at=starts_at - timedelta(minutes=4),
        lat=37.7750,
        lng=-122.4194,
        accuracy_meters=18.0,
        biometric_verified=True,
    )
    assert check_in.sync_status is SyncStatus.ACCEPTED
    assert check_in.reasons == ()
    assert check_in.target_shift_status is ShiftStatus.IN_PROGRESS
    assert not check_in.should_materialize_timesheet

    check_out = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_OUT,
        worker_id=worker_id,
        shift_status=ShiftStatus.IN_PROGRESS,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=ends_at + timedelta(minutes=2),
        server_received_at=ends_at + timedelta(hours=1),  # delayed offline sync is valid!
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=100.0,  # boundary: <= 100m is valid
        biometric_verified=True,
        is_online_submission=False,
    )
    assert check_out.sync_status is SyncStatus.ACCEPTED
    assert check_out.reasons == ()
    assert check_out.target_shift_status is ShiftStatus.COMPLETED
    assert check_out.should_materialize_timesheet


def test_geofence_gps_and_clock_skew_route_to_exception_review() -> None:
    worker_id = uuid.uuid4()
    geofence = Geofence(latitude=37.7749, longitude=-122.4194, radius_meters=100)
    starts_at = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
    ends_at = datetime(2026, 12, 29, 17, 0, tzinfo=UTC)

    # 1. Outside geofence
    outside = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_id,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at,
        server_received_at=starts_at,
        lat=37.7800,
        lng=-122.4194,
        accuracy_meters=15.0,
        biometric_verified=True,
    )
    assert outside.sync_status is SyncStatus.CONFLICT
    assert ConflictReason.GEOFENCE_OUT_OF_RANGE in outside.reasons
    assert outside.target_shift_status is ShiftStatus.EXCEPTION_REVIEW

    # 2. GPS unavailable and poor accuracy
    no_gps = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_id,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at,
        server_received_at=starts_at,
        lat=None,
        lng=None,
        accuracy_meters=None,
        biometric_verified=True,
    )
    assert ConflictReason.GPS_UNAVAILABLE in no_gps.reasons
    assert no_gps.target_shift_status is ShiftStatus.EXCEPTION_REVIEW

    poor_acc = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_id,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at,
        server_received_at=starts_at,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=100.1,
        biometric_verified=True,
    )
    assert ConflictReason.GPS_POOR_ACCURACY in poor_acc.reasons

    # 3. Clock skew outside [start - 60m, end + 120m]
    too_early = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_id,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at - timedelta(minutes=61),
        server_received_at=starts_at - timedelta(minutes=61),
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
    )
    assert ConflictReason.CLOCK_SKEW_OUT_OF_WINDOW in too_early.reasons

    too_late = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_OUT,
        worker_id=worker_id,
        shift_status=ShiftStatus.IN_PROGRESS,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=ends_at + timedelta(minutes=121),
        server_received_at=ends_at + timedelta(minutes=121),
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
    )
    assert ConflictReason.CLOCK_SKEW_OUT_OF_WINDOW in too_late.reasons

    # 4. Online clock skew > 5 minutes (or future clock > 5m)
    online_skew = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_id,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at,
        server_received_at=starts_at + timedelta(minutes=6),
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
        is_online_submission=True,
    )
    assert ConflictReason.CLOCK_SKEW_ONLINE_DRIFT in online_skew.reasons

    # 5. CHECK_OUT earlier than accepted CHECK_IN routes to EXCEPTION_REVIEW
    backward_checkout = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_OUT,
        worker_id=worker_id,
        shift_status=ShiftStatus.IN_PROGRESS,
        shift_assigned_worker_id=worker_id,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at - timedelta(minutes=5),
        server_received_at=starts_at,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
        accepted_check_in_at=starts_at,
    )
    assert backward_checkout.sync_status is SyncStatus.CONFLICT
    assert ConflictReason.CLOCK_SKEW_OUT_OF_WINDOW in backward_checkout.reasons
    assert backward_checkout.target_shift_status is ShiftStatus.EXCEPTION_REVIEW
    assert not backward_checkout.should_materialize_timesheet


def test_reassigned_completed_or_approved_shift_never_overwritten() -> None:
    worker_a = uuid.uuid4()
    worker_b = uuid.uuid4()
    geofence = Geofence(latitude=37.7749, longitude=-122.4194, radius_meters=150)
    starts_at = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
    ends_at = datetime(2026, 12, 29, 17, 0, tzinfo=UTC)

    reassigned = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_IN,
        worker_id=worker_a,
        shift_status=ShiftStatus.ASSIGNED,
        shift_assigned_worker_id=worker_b,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=starts_at,
        server_received_at=starts_at,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
    )
    assert reassigned.sync_status is SyncStatus.CONFLICT
    assert ConflictReason.SHIFT_REASSIGNED in reassigned.reasons
    assert reassigned.target_shift_status is None

    completed = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_OUT,
        worker_id=worker_a,
        shift_status=ShiftStatus.COMPLETED,
        shift_assigned_worker_id=worker_a,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=ends_at,
        server_received_at=ends_at,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
    )
    assert completed.sync_status is SyncStatus.CONFLICT
    assert ConflictReason.SHIFT_ALREADY_COMPLETED in completed.reasons
    assert completed.target_shift_status is None

    approved = evaluate_attendance_event(
        event_type=AttendanceEventType.CHECK_OUT,
        worker_id=worker_a,
        shift_status=ShiftStatus.APPROVED,
        shift_assigned_worker_id=worker_a,
        shift_starts_at=starts_at,
        shift_ends_at=ends_at,
        geofence=geofence,
        client_recorded_at=ends_at,
        server_received_at=ends_at,
        lat=37.7749,
        lng=-122.4194,
        accuracy_meters=10.0,
        biometric_verified=True,
    )
    assert approved.sync_status is SyncStatus.CONFLICT
    assert ConflictReason.SHIFT_ALREADY_APPROVED in approved.reasons
    assert approved.target_shift_status is None


def test_timesheet_payable_hours_and_version_locking() -> None:
    # Overnight shift: 22:00 to 06:30 (8.5h = 510m), 30m unpaid break -> 8.00h @ $25.50/hr = $204.00
    sched_start = datetime(2026, 12, 29, 22, 0, tzinfo=UTC)
    sched_end = datetime(2026, 12, 30, 6, 30, tzinfo=UTC)
    calc = calculate_timesheet_pay(
        scheduled_start=sched_start,
        scheduled_end=sched_end,
        actual_check_in=sched_start,
        actual_check_out=sched_end,
        pay_rate_cents=2550,
        unpaid_break_minutes=30,
    )
    assert calc.scheduled_minutes == 510
    assert calc.worked_minutes == 510
    assert calc.payable_minutes == 480
    assert calc.payable_hours == Decimal("8.00")
    assert calc.gross_pay_cents == 20400

    # Fractional hour: 75 minutes @ $20.00/hr = 1.25h = $25.00
    calc_frac = calculate_timesheet_pay(
        scheduled_start=sched_start,
        scheduled_end=sched_start + timedelta(hours=2),
        actual_check_in=sched_start,
        actual_check_out=sched_start + timedelta(minutes=75),
        pay_rate_cents=2000,
    )
    assert calc_frac.payable_minutes == 75
    assert calc_frac.payable_hours == Decimal("1.25")
    assert calc_frac.gross_pay_cents == 2500

    with pytest.raises(TimesheetDomainError):
        calculate_timesheet_pay(
            scheduled_start=sched_start,
            scheduled_end=sched_end,
            actual_check_in=sched_end,
            actual_check_out=sched_start,
            pay_rate_cents=2000,
        )

    check_timesheet_version(current_version=2, expected_version=2)
    with pytest.raises(TimesheetVersionConflictError):
        check_timesheet_version(current_version=3, expected_version=2)
