"""Phase 1 user_devices, immutable attendance_events, and derived timesheets with RLS.

Revision ID: 0003_phase1_attendance_sync
Revises: 0002_phase1_tenancy_and_shifts
Create Date: 2026-12-29 12:00:00+00:00
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase1_attendance_sync"
down_revision: str | Sequence[str] | None = "0002_phase1_tenancy_and_shifts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PG_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

ATTENDANCE_EVENT_TYPE_VALUES = ("CHECK_IN", "CHECK_OUT")
ATTENDANCE_SYNC_STATUS_VALUES = ("ACCEPTED", "CONFLICT")
TIMESHEET_STATUS_VALUES = ("PENDING_APPROVAL", "APPROVED", "LOCKED_FOR_PAYROLL")


def _validated_app_role() -> str:
    role = os.environ.get("APP_DB_USER", "shiftpulse_app")
    if not _PG_IDENT_RE.match(role):
        raise ValueError(f"Invalid PostgreSQL role identifier: {role!r}")
    return role


def upgrade() -> None:
    bind = op.get_bind()

    # 1. PostgreSQL native enums
    postgresql.ENUM(*ATTENDANCE_EVENT_TYPE_VALUES, name="attendance_event_type").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*ATTENDANCE_SYNC_STATUS_VALUES, name="attendance_sync_status").create(
        bind, checkfirst=True
    )
    postgresql.ENUM(*TIMESHEET_STATUS_VALUES, name="timesheet_status").create(
        bind, checkfirst=True
    )

    # 2. Enrolled Worker Device Keys (EC P-256)
    op.create_table(
        "user_devices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("device_identifier", sa.String(length=128), nullable=False),
        sa.Column("platform", sa.String(length=32), nullable=False),
        sa.Column("public_key_pem", sa.Text(), nullable=False),
        sa.Column("storage_mode", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "enrolled_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "org_id",
            "user_id",
            "device_identifier",
            name="uq_user_devices_org_user_device",
        ),
    )
    op.create_index("ix_user_devices_org_user", "user_devices", ["org_id", "user_id"])

    # 3. Immutable append-only Attendance Events ledger
    op.create_table(
        "attendance_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("shifts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "worker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "device_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user_devices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "event_type",
            postgresql.ENUM(
                *ATTENDANCE_EVENT_TYPE_VALUES, name="attendance_event_type", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "sync_status",
            postgresql.ENUM(
                *ATTENDANCE_SYNC_STATUS_VALUES, name="attendance_sync_status", create_type=False
            ),
            nullable=False,
        ),
        sa.Column(
            "conflict_reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("client_recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "server_received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("monotonic_uptime_ms", sa.BigInteger(), nullable=False),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("accuracy_meters", sa.Float(), nullable=True),
        sa.Column("distance_meters", sa.Float(), nullable=True),
        sa.Column("biometric_verified", sa.Boolean(), nullable=False),
        sa.Column("signature", sa.Text(), nullable=False),
        sa.Column("exception_note", sa.Text(), nullable=True),
        sa.UniqueConstraint("org_id", "event_id", name="uq_attendance_events_org_event_id"),
        sa.CheckConstraint("monotonic_uptime_ms >= 0", name="ck_attendance_events_uptime"),
    )
    op.create_index(
        "ix_attendance_events_org_shift",
        "attendance_events",
        ["org_id", "shift_id", "client_recorded_at"],
    )
    op.create_index(
        "ix_attendance_events_org_worker",
        "attendance_events",
        ["org_id", "worker_id", "server_received_at"],
    )
    op.create_index(
        "ix_attendance_events_org_sync_status",
        "attendance_events",
        ["org_id", "sync_status"],
    )

    # 4. Derived versioned Timesheets
    op.create_table(
        "timesheets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "client_tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("client_tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "work_site_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("work_sites.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "shift_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("shifts.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "worker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(*TIMESHEET_STATUS_VALUES, name="timesheet_status", create_type=False),
            nullable=False,
            server_default=sa.text("'PENDING_APPROVAL'::timesheet_status"),
        ),
        sa.Column("check_in_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("check_out_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_minutes", sa.Integer(), nullable=False),
        sa.Column("worked_minutes", sa.Integer(), nullable=False),
        sa.Column(
            "unpaid_break_minutes", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column("payable_minutes", sa.Integer(), nullable=False),
        sa.Column("payable_hours", sa.Numeric(8, 2), nullable=False),
        sa.Column("pay_rate_cents", sa.Integer(), nullable=False),
        sa.Column("gross_pay_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column(
            "approved_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "org_id", "shift_id", "worker_id", name="uq_timesheets_org_shift_worker"
        ),
        sa.CheckConstraint("check_out_at >= check_in_at", name="ck_timesheets_window"),
        sa.CheckConstraint("payable_minutes >= 0", name="ck_timesheets_payable_minutes"),
        sa.CheckConstraint("gross_pay_cents >= 0", name="ck_timesheets_gross_pay"),
        sa.CheckConstraint("version >= 1", name="ck_timesheets_version_positive"),
    )
    op.create_index("ix_timesheets_org_worker", "timesheets", ["org_id", "worker_id"])
    op.create_index(
        "ix_timesheets_org_tenant_site",
        "timesheets",
        ["org_id", "client_tenant_id", "work_site_id"],
    )
    op.create_index("ix_timesheets_org_status", "timesheets", ["org_id", "status"])

    # 5. Enable & force PostgreSQL RLS on all three tenant-owned tables
    for table_name in ("user_devices", "attendance_events", "timesheets"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table_name}_org_isolation ON {table_name}
            USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
            """
        )

    # 6. Least-privilege runtime role grants (attendance_events is strictly append-only)
    app_role = _validated_app_role()
    op.execute(
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE user_devices, timesheets TO "{app_role}"'
    )
    op.execute(f'REVOKE ALL ON TABLE attendance_events FROM "{app_role}"')
    op.execute(f'GRANT SELECT, INSERT ON TABLE attendance_events TO "{app_role}"')


def downgrade() -> None:
    app_role = _validated_app_role()
    op.execute(
        f'REVOKE ALL ON TABLE user_devices, attendance_events, timesheets FROM "{app_role}"'
    )

    op.drop_index("ix_timesheets_org_status", table_name="timesheets")
    op.drop_index("ix_timesheets_org_tenant_site", table_name="timesheets")
    op.drop_index("ix_timesheets_org_worker", table_name="timesheets")
    op.drop_table("timesheets")

    op.drop_index("ix_attendance_events_org_sync_status", table_name="attendance_events")
    op.drop_index("ix_attendance_events_org_worker", table_name="attendance_events")
    op.drop_index("ix_attendance_events_org_shift", table_name="attendance_events")
    op.drop_table("attendance_events")

    op.drop_index("ix_user_devices_org_user", table_name="user_devices")
    op.drop_table("user_devices")

    bind = op.get_bind()
    postgresql.ENUM(*TIMESHEET_STATUS_VALUES, name="timesheet_status").drop(bind, checkfirst=True)
    postgresql.ENUM(*ATTENDANCE_SYNC_STATUS_VALUES, name="attendance_sync_status").drop(
        bind, checkfirst=True
    )
    postgresql.ENUM(*ATTENDANCE_EVENT_TYPE_VALUES, name="attendance_event_type").drop(
        bind, checkfirst=True
    )
