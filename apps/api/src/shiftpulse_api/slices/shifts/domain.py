"""Pure-Python Shifts domain: canonical 11-state ShiftStatus enum and state-machine rules."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum


class ShiftStatus(StrEnum):
    """Canonical 11-state Shift lifecycle enum (Phases 1-3)."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    NO_SHOW_RISK = "NO_SHOW_RISK"
    BACKFILL_IN_PROGRESS = "BACKFILL_IN_PROGRESS"
    COMPLETED = "COMPLETED"
    EXCEPTION_REVIEW = "EXCEPTION_REVIEW"
    DISPUTED = "DISPUTED"
    APPROVED = "APPROVED"
    LOCKED_FOR_PAYROLL = "LOCKED_FOR_PAYROLL"


class ShiftDomainError(ValueError):
    """Base pure-Python domain error for Shift invariants."""


class ShiftTransitionError(ShiftDomainError):
    """Raised when a ShiftStatus transition violates the canonical state machine."""


class ShiftWindowError(ShiftDomainError):
    """Raised when a Shift's start/end window is invalid."""


class ShiftClaimError(ShiftDomainError):
    """Raised when a Shift cannot be claimed by a Worker."""


class ShiftVersionConflictError(ShiftDomainError):
    """Raised when an optimistic concurrency version check fails."""


# Phase 1 active transitions (remaining states activate in Phases 2-3).
PHASE_1_ALLOWED_TRANSITIONS: dict[ShiftStatus, frozenset[ShiftStatus]] = {
    ShiftStatus.DRAFT: frozenset({ShiftStatus.PUBLISHED, ShiftStatus.ASSIGNED}),
    ShiftStatus.PUBLISHED: frozenset({ShiftStatus.ASSIGNED}),
    ShiftStatus.ASSIGNED: frozenset({ShiftStatus.IN_PROGRESS, ShiftStatus.EXCEPTION_REVIEW}),
    ShiftStatus.IN_PROGRESS: frozenset({ShiftStatus.COMPLETED, ShiftStatus.EXCEPTION_REVIEW}),
    ShiftStatus.COMPLETED: frozenset({ShiftStatus.APPROVED, ShiftStatus.EXCEPTION_REVIEW}),
    ShiftStatus.EXCEPTION_REVIEW: frozenset({ShiftStatus.APPROVED}),
}


def can_transition_shift(current: ShiftStatus, target: ShiftStatus) -> bool:
    """Return True if `current -> target` is an active Phase 1 transition."""
    return target in PHASE_1_ALLOWED_TRANSITIONS.get(current, frozenset())


def validate_shift_transition(current: ShiftStatus, target: ShiftStatus) -> None:
    """Raise ShiftTransitionError if `current -> target` is not allowed."""
    if not can_transition_shift(current, target):
        raise ShiftTransitionError(
            f"Cannot transition Shift from '{current.value}' to '{target.value}'."
        )


def validate_shift_window(starts_at: datetime, ends_at: datetime) -> None:
    """Ensure Shift timestamps are timezone-aware and `ends_at > starts_at`."""
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise ShiftWindowError("Shift starts_at and ends_at must be timezone-aware.")
    if ends_at <= starts_at:
        raise ShiftWindowError("Shift ends_at must be strictly after starts_at.")


def validate_shift_claim(
    status: ShiftStatus,
    assigned_worker_id: uuid.UUID | None,
) -> None:
    """Ensure a Shift is PUBLISHED and unassigned before a Worker can claim it."""
    if status != ShiftStatus.PUBLISHED or assigned_worker_id is not None:
        raise ShiftClaimError(
            f"Shift cannot be claimed in status '{status.value}'."
        )


EDITABLE_SHIFT_STATUSES: frozenset[ShiftStatus] = frozenset(
    {ShiftStatus.DRAFT, ShiftStatus.PUBLISHED}
)


def validate_shift_editable(status: ShiftStatus) -> None:
    """Ensure manager detail edits only happen while a Shift is DRAFT or PUBLISHED."""
    if status not in EDITABLE_SHIFT_STATUSES:
        raise ShiftTransitionError(
            f"Shift cannot be edited while in status '{status.value}'."
        )


def check_optimistic_version(*, current_version: int, expected_version: int) -> None:
    """Raise ShiftVersionConflictError when optimistic lock versions differ."""
    if current_version != expected_version:
        raise ShiftVersionConflictError(
            f"Shift version conflict: expected {expected_version}, current is {current_version}."
        )
