"""Pure-Python Timesheets domain: payable-hours math, status enum, and optimistic locking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum


class TimesheetStatus(StrEnum):
    """Lifecycle status of a derived Worker Timesheet."""

    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    LOCKED_FOR_PAYROLL = "LOCKED_FOR_PAYROLL"


class TimesheetDomainError(ValueError):
    """Base pure-Python domain error for Timesheet invariants."""


class TimesheetVersionConflictError(TimesheetDomainError):
    """Raised when a Timesheet optimistic concurrency version check fails."""


@dataclass(frozen=True, slots=True)
class TimesheetPayCalculation:
    """Exact derived payable-time and gross-pay calculation for a Shift."""

    scheduled_minutes: int
    worked_minutes: int
    payable_minutes: int
    payable_hours: Decimal
    gross_pay_cents: int


def _minutes_between(start: datetime, end: datetime) -> int:
    delta_seconds = Decimal(str((end - start).total_seconds()))
    return int((delta_seconds / Decimal("60")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_timesheet_pay(
    *,
    scheduled_start: datetime,
    scheduled_end: datetime,
    actual_check_in: datetime,
    actual_check_out: datetime,
    pay_rate_cents: int,
    unpaid_break_minutes: int = 0,
) -> TimesheetPayCalculation:
    """Compute scheduled/worked/payable minutes, payable hours, and gross pay in cents."""
    if (
        scheduled_start.tzinfo is None
        or scheduled_end.tzinfo is None
        or actual_check_in.tzinfo is None
        or actual_check_out.tzinfo is None
    ):
        raise TimesheetDomainError("All Timesheet timestamps must be timezone-aware.")

    if scheduled_end <= scheduled_start:
        raise TimesheetDomainError("scheduled_end must be strictly after scheduled_start.")
    if actual_check_out < actual_check_in:
        raise TimesheetDomainError("actual_check_out cannot be earlier than actual_check_in.")
    if pay_rate_cents < 0:
        raise TimesheetDomainError("pay_rate_cents cannot be negative.")
    if unpaid_break_minutes < 0:
        raise TimesheetDomainError("unpaid_break_minutes cannot be negative.")

    scheduled_minutes = _minutes_between(scheduled_start, scheduled_end)
    worked_minutes = _minutes_between(actual_check_in, actual_check_out)
    payable_minutes = max(0, worked_minutes - unpaid_break_minutes)
    payable_hours = (Decimal(payable_minutes) / Decimal("60")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    gross_pay_cents = int(
        (Decimal(payable_minutes) * Decimal(pay_rate_cents) / Decimal("60")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    return TimesheetPayCalculation(
        scheduled_minutes=scheduled_minutes,
        worked_minutes=worked_minutes,
        payable_minutes=payable_minutes,
        payable_hours=payable_hours,
        gross_pay_cents=gross_pay_cents,
    )


def check_timesheet_version(*, current_version: int, expected_version: int) -> None:
    """Raise TimesheetVersionConflictError when optimistic lock versions differ."""
    if current_version != expected_version:
        raise TimesheetVersionConflictError(
            f"Timesheet version conflict: expected {expected_version}, "
            f"current is {current_version}."
        )
