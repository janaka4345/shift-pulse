"""Pure-Python Shifts domain: canonical 11-state ShiftStatus enum."""

from __future__ import annotations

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
