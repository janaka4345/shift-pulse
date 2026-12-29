"""Real-PostgreSQL 18 integration tests for migrations, RLS isolation, and audit_logs."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse, urlunparse

import httpx2
import psycopg
import pytest
from sqlalchemy import CursorResult, text

from shiftpulse_api.config import Settings
from shiftpulse_api.main import create_app
from shiftpulse_api.shared.audit import record_audit_log
from shiftpulse_api.shared.db import (
    create_async_db_engine,
    create_session_factory,
    set_rls_org_id,
)
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.identity.domain import Role
from shiftpulse_api.slices.identity.jwks import mint_test_token

API_ROOT = Path(__file__).resolve().parents[1]
ADMIN_DB_URL = os.environ.get("TEST_POSTGRES_ADMIN_URL", "")
APP_DB_USER = os.environ.get("TEST_POSTGRES_APP_USER", "shiftpulse_app")
APP_DB_PASSWORD = os.environ.get("TEST_POSTGRES_APP_PASSWORD", "shiftpulse-app-local-password")

pytestmark = pytest.mark.skipif(
    not ADMIN_DB_URL,
    reason="Set TEST_POSTGRES_ADMIN_URL to run real-PostgreSQL RLS integration tests.",
)


def _replace_credentials(dsn: str, username: str, password: str) -> str:
    parsed = urlparse(dsn)
    host_port = parsed.hostname or "127.0.0.1"
    if parsed.port:
        host_port = f"{host_port}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=f"{username}:{password}@{host_port}"))


@pytest.fixture(scope="module")
def migrated_postgres() -> tuple[str, str]:
    """Run Alembic upgrade head against real Postgres and return (admin_sync_dsn, app_async_dsn)."""
    env = os.environ.copy()
    env["DATABASE_SYNC_URL"] = ADMIN_DB_URL
    env["DATABASE_URL"] = ADMIN_DB_URL
    env["APP_DB_PASSWORD"] = APP_DB_PASSWORD

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"alembic upgrade head failed:\n{result.stdout}\n{result.stderr}"

    sync_admin = ADMIN_DB_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    app_dsn = _replace_credentials(sync_admin, APP_DB_USER, APP_DB_PASSWORD)
    app_async_dsn = app_dsn.replace("postgresql://", "postgresql+psycopg://", 1)
    return sync_admin, app_async_dsn


def test_migrations_enable_pgvector_reserve_ai_schema_and_enforce_least_privilege_role(
    migrated_postgres: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_postgres
    app_sync_dsn = app_async_dsn.replace("postgresql+psycopg://", "postgresql://", 1)

    with psycopg.connect(admin_dsn) as conn, conn.cursor() as cur:
        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        assert cur.fetchone() == ("vector",)

        cur.execute(
            "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'ai'"
        )
        assert cur.fetchone() == ("ai",)

        cur.execute(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s",
            (APP_DB_USER,),
        )
        row = cur.fetchone()
        assert row == (False, False)

    # Runtime app role must never be able to CREATE TABLE in ai or public schemas
    with psycopg.connect(app_sync_dsn, autocommit=True) as app_conn, app_conn.cursor() as cur:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("CREATE TABLE ai.runtime_ddl_forbidden (id int)")

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute("CREATE TABLE public.runtime_ddl_forbidden (id int)")


@pytest.mark.asyncio
async def test_rls_blocks_cross_org_reads_and_writes_without_where_org_id(
    migrated_postgres: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_postgres
    org_a = generate_uuid7()
    org_b = generate_uuid7()
    user_a = generate_uuid7()
    user_b = generate_uuid7()

    # Seed two Organizations and two Users via admin role
    with psycopg.connect(admin_dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO organizations (id, workos_org_id, name, slug)
            VALUES (%s, %s, 'Org Alpha', %s), (%s, %s, 'Org Beta', %s)
            """,
            (
                org_a,
                f"org_{org_a.hex}",
                f"org-alpha-{org_a.hex}",
                org_b,
                f"org_{org_b.hex}",
                f"org-beta-{org_b.hex}",
            ),
        )
        cur.execute(
            """
            INSERT INTO users (id, org_id, workos_user_id, email, full_name, role)
            VALUES (%s, %s, %s, %s, 'Alice Alpha', 'org_admin'),
                   (%s, %s, %s, %s, 'Bob Beta', 'org_admin')
            """,
            (
                user_a,
                org_a,
                f"user_{user_a.hex}",
                f"alice+{user_a.hex}@alpha.test",
                user_b,
                org_b,
                f"user_{user_b.hex}",
                f"bob+{user_b.hex}@beta.test",
            ),
        )
        conn.commit()

    engine = create_async_db_engine(app_async_dsn)
    session_factory = create_session_factory(engine)
    try:
        # 1. With app.org_id unset, SELECT * FROM users returns 0 rows
        async with session_factory() as session:
            rows: list[Any] = list((await session.execute(text("SELECT id FROM users"))).scalars())
            assert rows == []

        # 2. With app.org_id = org_a, unfiltered SELECT returns ONLY org_a's user
        async with session_factory() as session:
            await set_rls_org_id(session, org_a)
            rows_a: list[Any] = list(
                (await session.execute(text("SELECT id FROM users"))).scalars()
            )
            assert rows_a == [user_a]

            # Cross-org UPDATE affects 0 rows
            update_res = cast(
                CursorResult[Any],
                await session.execute(
                    text("UPDATE users SET full_name = 'Tampered' WHERE id = :target_id"),
                    {"target_id": user_b},
                ),
            )
            assert update_res.rowcount == 0
            await session.commit()

        # 3. With app.org_id = org_a, cross-org INSERT is rejected by RLS WITH CHECK
        async with session_factory() as session:
            await set_rls_org_id(session, org_a)
            with pytest.raises(Exception) as exc_info:
                await session.execute(
                    text(
                        """
                        INSERT INTO users (id, org_id, workos_user_id, email, full_name, role)
                        VALUES (:id, :org_id, :wid, :email, 'Intruder', 'worker')
                        """
                    ),
                    {
                        "id": generate_uuid7(),
                        "org_id": org_b,
                        "wid": f"user_{uuid.uuid4().hex[:12]}",
                        "email": f"intruder+{uuid.uuid4().hex[:8]}@beta.test",
                    },
                )
            assert "row-level security" in str(exc_info.value).lower()
            await session.rollback()

        # 4. Verify Org B's row remained completely untouched
        async with session_factory() as session:
            await set_rls_org_id(session, org_b)
            name_b: str = (
                await session.execute(
                    text("SELECT full_name FROM users WHERE id = :id"),
                    {"id": user_b},
                )
            ).scalar_one()
            assert name_b == "Bob Beta"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_logs_are_append_only_and_rls_isolated_over_http(
    migrated_postgres: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_postgres
    org_a = generate_uuid7()
    org_b = generate_uuid7()
    actor_a = generate_uuid7()
    actor_b = generate_uuid7()

    with psycopg.connect(admin_dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO organizations (id, workos_org_id, name, slug)
            VALUES (%s, %s, 'Audit Org A', %s), (%s, %s, 'Audit Org B', %s)
            """,
            (
                org_a,
                f"org_{org_a.hex}",
                f"audit-a-{org_a.hex}",
                org_b,
                f"org_{org_b.hex}",
                f"audit-b-{org_b.hex}",
            ),
        )
        conn.commit()

    engine = create_async_db_engine(app_async_dsn)
    session_factory = create_session_factory(engine)
    try:
        # Insert one audit log per org via app role under RLS
        async with session_factory() as session:
            await set_rls_org_id(session, org_a)
            log_a = await record_audit_log(
                session,
                org_id=org_a,
                actor_user_id=actor_a,
                actor_role=Role.ORG_ADMIN.value,
                action="organization.viewed",
                resource_type="organization",
                resource_id=org_a,
            )
            await session.commit()

        async with session_factory() as session:
            await set_rls_org_id(session, org_b)
            await record_audit_log(
                session,
                org_id=org_b,
                actor_user_id=actor_b,
                actor_role=Role.ORG_ADMIN.value,
                action="organization.viewed",
                resource_type="organization",
                resource_id=org_b,
            )
            await session.commit()

        # App role cannot UPDATE or DELETE audit_logs
        async with session_factory() as session:
            await set_rls_org_id(session, org_a)
            with pytest.raises(Exception) as update_exc:
                await session.execute(
                    text("UPDATE audit_logs SET action = 'tampered' WHERE id = :id"),
                    {"id": log_a.id},
                )
            assert "permission denied" in str(update_exc.value).lower()
            await session.rollback()

        async with session_factory() as session:
            await set_rls_org_id(session, org_a)
            with pytest.raises(Exception) as delete_exc:
                await session.execute(
                    text("DELETE FROM audit_logs WHERE id = :id"),
                    {"id": log_a.id},
                )
            assert "permission denied" in str(delete_exc.value).lower()
            await session.rollback()
    finally:
        await engine.dispose()

    # HTTP seam: GET /api/v1/audit-logs returns only the caller's Organization's audit logs
    settings = Settings(
        app_env="local",
        auth_mode="test_jwks",
        database_url=app_async_dsn,
        langfuse_enabled=False,
    )
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)
    transport = httpx2.ASGITransport(app=app)
    try:
        async with httpx2.AsyncClient(transport=transport, base_url="http://testserver") as client:
            token_a = mint_test_token(user_id=actor_a, org_id=org_a, role=Role.ORG_ADMIN)
            token_b = mint_test_token(user_id=actor_b, org_id=org_b, role=Role.ORG_ADMIN)

            res_a = await client.get(
                "/api/v1/audit-logs", headers={"Authorization": f"Bearer {token_a}"}
            )
            assert res_a.status_code == 200
            items_a = res_a.json()["items"]
            assert len(items_a) == 1
            assert items_a[0]["org_id"] == str(org_a)

            res_b = await client.get(
                "/api/v1/audit-logs", headers={"Authorization": f"Bearer {token_b}"}
            )
            assert res_b.status_code == 200
            items_b = res_b.json()["items"]
            assert len(items_b) == 1
            assert items_b[0]["org_id"] == str(org_b)
    finally:
        db_engine = getattr(app.state, "db_engine", None)
        if db_engine is not None:
            await db_engine.dispose()
