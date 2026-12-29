"""Phase 1 core identity tables, pgvector, ai schema, append-only audit_logs, and RLS.

Revision ID: 0001_phase1_core_rls
Revises:
Create Date: 2026-12-29 00:00:00+00:00
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_phase1_core_rls"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PG_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def _validated_app_role() -> str:
    role = os.environ.get("APP_DB_USER", "shiftpulse_app")
    if not _PG_IDENT_RE.match(role):
        raise ValueError(f"Invalid PostgreSQL role identifier: {role!r}")
    return role


def _quote_sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    # 1. Enable pgvector extension and reserve dedicated `ai` schema (no runtime DDL needed)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE SCHEMA IF NOT EXISTS ai")

    # 2. Core identity and organization tables (UUIDv7 primary keys)
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("workos_org_id", sa.String(length=128), nullable=False, unique=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False, unique=True),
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
    )

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("workos_user_id", sa.String(length=128), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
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
        sa.UniqueConstraint("org_id", "workos_user_id", name="uq_users_org_workos_user"),
        sa.UniqueConstraint("org_id", "email", name="uq_users_org_email"),
    )
    op.create_index("ix_users_org_id", "users", ["org_id"])

    op.create_table(
        "user_scope_grants",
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
        sa.Column("client_tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("work_site_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_user_scope_grants_org_user", "user_scope_grants", ["org_id", "user_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_audit_logs_org_created", "audit_logs", ["org_id", "created_at"])

    # 3. Enable & force Row-Level Security on every tenant-owned table
    op.execute("ALTER TABLE organizations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organizations FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY organizations_org_isolation ON organizations
        USING (id = NULLIF(current_setting('app.org_id', true), '')::uuid)
        WITH CHECK (id = NULLIF(current_setting('app.org_id', true), '')::uuid)
        """
    )

    for table_name in ("users", "user_scope_grants", "audit_logs"):
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table_name}_org_isolation ON {table_name}
            USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
            """
        )

    # 4. Provision non-superuser, NOBYPASSRLS runtime application role with least privilege.
    # Never overwrite an existing role's password on migration re-runs.
    app_role = _validated_app_role()
    app_password = os.environ.get("APP_DB_PASSWORD", "shiftpulse-app-local-password")
    quoted_pw = _quote_sql_literal(app_password)

    op.execute(
        f"""
        DO $shiftpulse_mig$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{app_role}') THEN
                EXECUTE format(
                    'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD %L',
                    '{app_role}',
                    {quoted_pw}
                );
            ELSE
                EXECUTE format(
                    'ALTER ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS',
                    '{app_role}'
                );
            END IF;
        END
        $shiftpulse_mig$;
        """
    )

    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute("REVOKE ALL ON SCHEMA ai FROM PUBLIC")
    op.execute(f'GRANT USAGE ON SCHEMA public TO "{app_role}"')
    op.execute(f'GRANT USAGE ON SCHEMA ai TO "{app_role}"')
    op.execute(
        f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE '
        f'organizations, users, user_scope_grants TO "{app_role}"'
    )
    # Append-only audit_logs: no UPDATE, DELETE, or TRUNCATE for runtime role
    op.execute(f'REVOKE ALL ON TABLE audit_logs FROM "{app_role}"')
    op.execute(f'GRANT SELECT, INSERT ON TABLE audit_logs TO "{app_role}"')


def downgrade() -> None:
    app_role = _validated_app_role()
    op.execute(f'REVOKE ALL ON TABLE audit_logs FROM "{app_role}"')
    op.execute(
        f'REVOKE ALL ON TABLE organizations, users, user_scope_grants FROM "{app_role}"'
    )
    op.execute(f'REVOKE USAGE ON SCHEMA ai FROM "{app_role}"')
    op.execute(f'REVOKE USAGE ON SCHEMA public FROM "{app_role}"')

    op.drop_index("ix_audit_logs_org_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_user_scope_grants_org_user", table_name="user_scope_grants")
    op.drop_table("user_scope_grants")
    op.drop_index("ix_users_org_id", table_name="users")
    op.drop_table("users")
    op.drop_table("organizations")
    op.execute("DROP SCHEMA IF EXISTS ai")
