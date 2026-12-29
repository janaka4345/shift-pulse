"""Phase 1 tenancy (client_tenants, work_sites) and shifts (11-state shift_status enum) with RLS.

Revision ID: 0002_phase1_tenancy_and_shifts
Revises: 0001_phase1_core_rls
Create Date: 2026-12-29 06:00:00+00:00
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase1_tenancy_and_shifts"
down_revision: str | Sequence[str] | None = "0001_phase1_core_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PG_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

SHIFT_STATUS_VALUES = (
    "DRAFT",
    "PUBLISHED",
    "ASSIGNED",
    "IN_PROGRESS",
    "NO_SHOW_RISK",
    "BACKFILL_IN_PROGRESS",
    "COMPLETED",
    "EXCEPTION_REVIEW",
    "DISPUTED",
    "APPROVED",
    "LOCKED_FOR_PAYROLL",
)


def _validated_app_role() -> str:
    role = os.environ.get("APP_DB_USER", "shiftpulse_app")
    if not _PG_IDENT_RE.match(role):
        raise ValueError(f"Invalid PostgreSQL role identifier: {role!r}")
    return role


def upgrade() -> None:
    # 1. Canonical 11-state ShiftStatus PostgreSQL enum
    shift_status_enum = postgresql.ENUM(*SHIFT_STATUS_VALUES, name="shift_status")
    shift_status_enum.create(op.get_bind(), checkfirst=True)

    # 2. Client Tenants
    op.create_table(
        "client_tenants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.UniqueConstraint("org_id", "slug", name="uq_client_tenants_org_slug"),
    )
    op.create_index("ix_client_tenants_org_id", "client_tenants", ["org_id"])

    # 3. Work Sites with circular Geofence
    op.create_table(
        "work_sites",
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
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default=sa.text("'UTC'")),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("radius_meters", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.CheckConstraint("latitude >= -90.0 AND latitude <= 90.0", name="ck_work_sites_latitude"),
        sa.CheckConstraint(
            "longitude >= -180.0 AND longitude <= 180.0", name="ck_work_sites_longitude"
        ),
        sa.CheckConstraint(
            "radius_meters >= 1 AND radius_meters <= 50000", name="ck_work_sites_radius_meters"
        ),
    )
    op.create_index("ix_work_sites_org_tenant", "work_sites", ["org_id", "client_tenant_id"])

    # 4. Enforce parent-tier hierarchy and FKs on user_scope_grants
    op.create_foreign_key(
        "fk_user_scope_grants_client_tenant",
        "user_scope_grants",
        "client_tenants",
        ["client_tenant_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_user_scope_grants_work_site",
        "user_scope_grants",
        "work_sites",
        ["work_site_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "ck_user_scope_grants_hierarchy",
        "user_scope_grants",
        "work_site_id IS NULL OR client_tenant_id IS NOT NULL",
    )
    op.execute(
        """
        ALTER TABLE user_scope_grants
        ADD CONSTRAINT uq_user_scope_grants_unique_scope
        UNIQUE NULLS NOT DISTINCT (org_id, user_id, client_tenant_id, work_site_id)
        """
    )

    # 5. Shifts with 11-state enum and optimistic version column
    op.create_table(
        "shifts",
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
            "assigned_worker_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "status",
            postgresql.ENUM(*SHIFT_STATUS_VALUES, name="shift_status", create_type=False),
            nullable=False,
            server_default=sa.text("'DRAFT'::shift_status"),
        ),
        sa.Column("role_required", sa.String(length=120), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pay_rate_cents", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default=sa.text("'USD'")),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.CheckConstraint("ends_at > starts_at", name="ck_shifts_window"),
        sa.CheckConstraint("pay_rate_cents >= 0", name="ck_shifts_pay_rate_non_negative"),
        sa.CheckConstraint("version >= 1", name="ck_shifts_version_positive"),
    )
    op.create_index("ix_shifts_org_status_starts", "shifts", ["org_id", "status", "starts_at"])
    op.create_index(
        "ix_shifts_org_tenant_site", "shifts", ["org_id", "client_tenant_id", "work_site_id"]
    )
    op.create_index("ix_shifts_org_worker", "shifts", ["org_id", "assigned_worker_id"])

    # 6. Enable & force PostgreSQL RLS on every new tenant-owned table
    for table_name in ("client_tenants", "work_sites", "shifts"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table_name}_org_isolation ON {table_name}
            USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
            """
        )

    # 7. Grant runtime CRUD permissions to least-privilege application role
    app_role = _validated_app_role()
    op.execute(
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE '
        f'client_tenants, work_sites, shifts TO "{app_role}"'
    )


def downgrade() -> None:
    app_role = _validated_app_role()
    op.execute(f'REVOKE ALL ON TABLE client_tenants, work_sites, shifts FROM "{app_role}"')

    op.drop_index("ix_shifts_org_worker", table_name="shifts")
    op.drop_index("ix_shifts_org_tenant_site", table_name="shifts")
    op.drop_index("ix_shifts_org_status_starts", table_name="shifts")
    op.drop_table("shifts")

    op.drop_constraint(
        "uq_user_scope_grants_unique_scope", "user_scope_grants", type_="unique"
    )
    op.drop_constraint("ck_user_scope_grants_hierarchy", "user_scope_grants", type_="check")
    op.drop_constraint("fk_user_scope_grants_work_site", "user_scope_grants", type_="foreignkey")
    op.drop_constraint(
        "fk_user_scope_grants_client_tenant", "user_scope_grants", type_="foreignkey"
    )

    op.drop_index("ix_work_sites_org_tenant", table_name="work_sites")
    op.drop_table("work_sites")

    op.drop_index("ix_client_tenants_org_id", table_name="client_tenants")
    op.drop_table("client_tenants")

    shift_status_enum = postgresql.ENUM(*SHIFT_STATUS_VALUES, name="shift_status")
    shift_status_enum.drop(op.get_bind(), checkfirst=True)
