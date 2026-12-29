"""SQLAlchemy ORM models owned by the timesheets slice."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from shiftpulse_api.shared.db import Base
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.timesheets.domain import TimesheetStatus

TIMESHEET_STATUS_PG_ENUM = SAEnum(
    TimesheetStatus,
    name="timesheet_status",
    native_enum=True,
    create_type=False,
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
)


class Timesheet(Base):
    """Derived, versioned payable-hours projection keyed by (org_id, shift_id, worker_id)."""

    __tablename__ = "timesheets"
    __table_args__ = (
        UniqueConstraint("org_id", "shift_id", "worker_id", name="uq_timesheets_org_shift_worker"),
        CheckConstraint("check_out_at >= check_in_at", name="ck_timesheets_window"),
        CheckConstraint("payable_minutes >= 0", name="ck_timesheets_payable_minutes"),
        CheckConstraint("gross_pay_cents >= 0", name="ck_timesheets_gross_pay"),
        CheckConstraint("version >= 1", name="ck_timesheets_version_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    client_tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("client_tenants.id", ondelete="RESTRICT"), nullable=False
    )
    work_site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("work_sites.id", ondelete="RESTRICT"), nullable=False
    )
    shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="RESTRICT"), nullable=False
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[TimesheetStatus] = mapped_column(
        TIMESHEET_STATUS_PG_ENUM, nullable=False, default=TimesheetStatus.PENDING_APPROVAL
    )
    check_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    check_out_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    worked_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    unpaid_break_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payable_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    payable_hours: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    pay_rate_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    gross_pay_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC),
    )
