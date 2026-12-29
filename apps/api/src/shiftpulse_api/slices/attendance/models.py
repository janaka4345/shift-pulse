"""SQLAlchemy ORM models owned by the attendance slice."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from shiftpulse_api.shared.db import Base
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.attendance.domain import AttendanceEventType, SyncStatus

ATTENDANCE_EVENT_TYPE_PG_ENUM = SAEnum(
    AttendanceEventType,
    name="attendance_event_type",
    native_enum=True,
    create_type=False,
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
)

ATTENDANCE_SYNC_STATUS_PG_ENUM = SAEnum(
    SyncStatus,
    name="attendance_sync_status",
    native_enum=True,
    create_type=False,
    values_callable=lambda enum_cls: [member.value for member in enum_cls],
)


class UserDevice(Base):
    """Enrolled Worker device EC P-256 public key isolated by PostgreSQL RLS."""

    __tablename__ = "user_devices"
    __table_args__ = (
        UniqueConstraint(
            "org_id",
            "user_id",
            "device_identifier",
            name="uq_user_devices_org_user_device",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_identifier: Mapped[str] = mapped_column(String(128), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    public_key_pem: Mapped[str] = mapped_column(Text, nullable=False)
    storage_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enrolled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AttendanceEvent(Base):
    """Immutable append-only Worker Attendance Event with dual timestamps."""

    __tablename__ = "attendance_events"
    __table_args__ = (
        UniqueConstraint("org_id", "event_id", name="uq_attendance_events_org_event_id"),
        CheckConstraint("monotonic_uptime_ms >= 0", name="ck_attendance_events_uptime"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="RESTRICT"), nullable=False
    )
    worker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_devices.id", ondelete="RESTRICT"), nullable=False
    )
    event_type: Mapped[AttendanceEventType] = mapped_column(
        ATTENDANCE_EVENT_TYPE_PG_ENUM, nullable=False
    )
    sync_status: Mapped[SyncStatus] = mapped_column(
        ATTENDANCE_SYNC_STATUS_PG_ENUM, nullable=False
    )
    conflict_reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    client_recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    server_received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
    monotonic_uptime_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_meters: Mapped[float | None] = mapped_column(Float, nullable=True)
    biometric_verified: Mapped[bool] = mapped_column(Boolean, nullable=False)
    signature: Mapped[str] = mapped_column(Text, nullable=False)
    exception_note: Mapped[str | None] = mapped_column(Text, nullable=True)
