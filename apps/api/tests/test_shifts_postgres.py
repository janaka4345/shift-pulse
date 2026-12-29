"""Real-PostgreSQL 18 integration tests for Shifts lifecycle, scope, locking, and atomic claim."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import httpx2
import psycopg
import pytest

from shiftpulse_api.config import Settings
from shiftpulse_api.main import create_app
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.identity.domain import Role
from shiftpulse_api.slices.identity.jwks import mint_test_token

API_ROOT = Path(__file__).resolve().parents[1]
ADMIN_DB_URL = os.environ.get("TEST_POSTGRES_ADMIN_URL", "")
REDIS_URL = os.environ.get("TEST_REDIS_URL", "")
APP_DB_USER = os.environ.get("TEST_POSTGRES_APP_USER", "shiftpulse_app")
APP_DB_PASSWORD = os.environ.get("TEST_POSTGRES_APP_PASSWORD", "shiftpulse-app-local-password")

pytestmark = pytest.mark.skipif(
    not ADMIN_DB_URL,
    reason="Set TEST_POSTGRES_ADMIN_URL to run real-PostgreSQL shifts integration tests.",
)


def _replace_credentials(dsn: str, username: str, password: str) -> str:
    parsed = urlparse(dsn)
    host_port = parsed.hostname or "127.0.0.1"
    if parsed.port:
        host_port = f"{host_port}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=f"{username}:{password}@{host_port}"))


@pytest.fixture(scope="module")
def migrated_db() -> tuple[str, str]:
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


def _seed_org_and_users(
    admin_dsn: str,
    *,
    org_id: uuid.UUID,
    users: list[tuple[uuid.UUID, str, Role]],
) -> None:
    with psycopg.connect(admin_dsn) as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO organizations (id, workos_org_id, name, slug)
            VALUES (%s, %s, %s, %s)
            """,
            (org_id, f"org_{org_id.hex}", f"Shift Org {org_id.hex[:8]}", f"shift-org-{org_id.hex}"),
        )
        for user_id, name, role in users:
            cur.execute(
                """
                INSERT INTO users (id, org_id, workos_user_id, email, full_name, role)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    org_id,
                    f"user_{user_id.hex}",
                    f"{user_id.hex}@shifts.shiftpulse.io",
                    name,
                    role.value,
                ),
            )
        conn.commit()


@pytest.mark.asyncio
async def test_shift_lifecycle_site_manager_scope_optimistic_locking_and_audit(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    dispatcher_id = generate_uuid7()
    manager_id = generate_uuid7()
    worker_id = generate_uuid7()

    _seed_org_and_users(
        admin_dsn,
        org_id=org_id,
        users=[
            (admin_id, "Org Admin", Role.ORG_ADMIN),
            (dispatcher_id, "Ops Dispatcher", Role.OPS_DISPATCHER),
            (manager_id, "Scoped Site Manager", Role.SITE_MANAGER),
            (worker_id, "Field Worker", Role.WORKER),
        ],
    )

    settings = Settings(
        app_env="local",
        auth_mode="test_jwks",
        database_url=app_async_dsn,
        redis_url=REDIS_URL,
        langfuse_enabled=False,
    )
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)

    admin_tok = mint_test_token(user_id=admin_id, org_id=org_id, role=Role.ORG_ADMIN)
    disp_tok = mint_test_token(user_id=dispatcher_id, org_id=org_id, role=Role.OPS_DISPATCHER)
    mgr_tok = mint_test_token(user_id=manager_id, org_id=org_id, role=Role.SITE_MANAGER)
    worker_tok = mint_test_token(user_id=worker_id, org_id=org_id, role=Role.WORKER)

    admin_hdr = {"Authorization": f"Bearer {admin_tok}"}
    disp_hdr = {"Authorization": f"Bearer {disp_tok}"}
    mgr_hdr = {"Authorization": f"Bearer {mgr_tok}"}
    worker_hdr = {"Authorization": f"Bearer {worker_tok}"}

    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            ct_a = (
                await client.post(
                    "/api/v1/client-tenants",
                    headers=admin_hdr,
                    json={"name": "Tenant Alpha", "slug": f"alpha-{org_id.hex[:6]}"},
                )
            ).json()
            ct_b = (
                await client.post(
                    "/api/v1/client-tenants",
                    headers=admin_hdr,
                    json={"name": "Tenant Beta", "slug": f"beta-{org_id.hex[:6]}"},
                )
            ).json()

            site_a = (
                await client.post(
                    "/api/v1/work-sites",
                    headers=admin_hdr,
                    json={
                        "client_tenant_id": ct_a["id"],
                        "name": "Alpha Site",
                        "address": "10 Alpha Rd",
                        "latitude": 12.97,
                        "longitude": 77.59,
                        "radius_meters": 120,
                    },
                )
            ).json()
            site_b = (
                await client.post(
                    "/api/v1/work-sites",
                    headers=admin_hdr,
                    json={
                        "client_tenant_id": ct_b["id"],
                        "name": "Beta Site",
                        "address": "20 Beta Rd",
                        "latitude": 12.99,
                        "longitude": 77.61,
                        "radius_meters": 120,
                    },
                )
            ).json()

            # Grant manager access ONLY to Tenant Alpha
            await client.post(
                "/api/v1/scope-grants",
                headers=admin_hdr,
                json={
                    "user_id": str(manager_id),
                    "client_tenant_id": ct_a["id"],
                    "work_site_id": None,
                },
            )

            starts_at = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
            ends_at = (datetime.now(UTC) + timedelta(hours=10)).isoformat()

            # Manager can create DRAFT Shift at site_a, but denied at site_b
            create_a = await client.post(
                "/api/v1/shifts",
                headers=mgr_hdr,
                json={
                    "work_site_id": site_a["id"],
                    "role_required": "Security Guard",
                    "starts_at": starts_at,
                    "ends_at": ends_at,
                    "pay_rate_cents": 2500,
                    "currency": "USD",
                },
            )
            assert create_a.status_code == 201, create_a.text
            shift_a = create_a.json()
            assert shift_a["status"] == "DRAFT"
            assert shift_a["version"] == 1

            denied_b = await client.post(
                "/api/v1/shifts",
                headers=mgr_hdr,
                json={
                    "work_site_id": site_b["id"],
                    "role_required": "Security Guard",
                    "starts_at": starts_at,
                    "ends_at": ends_at,
                    "pay_rate_cents": 2500,
                },
            )
            assert denied_b.status_code == 403

            # Dispatcher creates a Shift at site_b; Site Manager cannot read or mutate it
            shift_b = (
                await client.post(
                    "/api/v1/shifts",
                    headers=disp_hdr,
                    json={
                        "work_site_id": site_b["id"],
                        "role_required": "Barista",
                        "starts_at": starts_at,
                        "ends_at": ends_at,
                        "pay_rate_cents": 2000,
                    },
                )
            ).json()

            assert (
                await client.get(f"/api/v1/shifts/{shift_b['id']}", headers=mgr_hdr)
            ).status_code == 403
            assert (
                await client.patch(
                    f"/api/v1/shifts/{shift_b['id']}",
                    headers=mgr_hdr,
                    json={"version": 1, "pay_rate_cents": 2100},
                )
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/shifts/{shift_b['id']}/publish",
                    headers=mgr_hdr,
                    json={"version": 1},
                )
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/shifts/{shift_b['id']}/assign",
                    headers=mgr_hdr,
                    json={"version": 1, "worker_id": str(worker_id)},
                )
            ).status_code == 403
            mgr_list = await client.get("/api/v1/shifts", headers=mgr_hdr)
            assert [s["id"] for s in mgr_list.json()["items"]] == [shift_a["id"]]

            # Worker cannot see DRAFT shifts
            worker_drafts = await client.get("/api/v1/shifts", headers=worker_hdr)
            assert worker_drafts.status_code == 200
            assert worker_drafts.json()["items"] == []

            # Optimistic version edit succeeds with version=1 -> version=2
            edit_ok = await client.patch(
                f"/api/v1/shifts/{shift_a['id']}",
                headers=mgr_hdr,
                json={"version": 1, "pay_rate_cents": 2700},
            )
            assert edit_ok.status_code == 200
            assert edit_ok.json()["version"] == 2
            assert edit_ok.json()["pay_rate_cents"] == 2700

            # Stale version=1 edit fails with 409 Conflict
            edit_stale = await client.patch(
                f"/api/v1/shifts/{shift_a['id']}",
                headers=mgr_hdr,
                json={"version": 1, "pay_rate_cents": 3000},
            )
            assert edit_stale.status_code == 409
            assert edit_stale.headers["content-type"].startswith("application/problem+json")

            # Publish shift_a (DRAFT -> PUBLISHED, version 2 -> 3)
            pub_res = await client.post(
                f"/api/v1/shifts/{shift_a['id']}/publish",
                headers=disp_hdr,
                json={"version": 2},
            )
            assert pub_res.status_code == 200
            assert pub_res.json()["status"] == "PUBLISHED"
            assert pub_res.json()["version"] == 3

            # Worker now sees the PUBLISHED shift
            worker_open = await client.get("/api/v1/shifts", headers=worker_hdr)
            assert [s["id"] for s in worker_open.json()["items"]] == [shift_a["id"]]

            # Direct assign on shift_b (DRAFT -> ASSIGNED)
            assign_res = await client.post(
                f"/api/v1/shifts/{shift_b['id']}/assign",
                headers=disp_hdr,
                json={"version": 1, "worker_id": str(worker_id)},
            )
            assert assign_res.status_code == 200
            assert assign_res.json()["status"] == "ASSIGNED"
            assert assign_res.json()["assigned_worker_id"] == str(worker_id)

            # Editing an ASSIGNED shift is rejected with 409 Conflict
            edit_assigned = await client.patch(
                f"/api/v1/shifts/{shift_b['id']}",
                headers=disp_hdr,
                json={"version": 2, "pay_rate_cents": 9999},
            )
            assert edit_assigned.status_code == 409

            # Cross-Organization RLS isolation: Org B cannot see or claim Org A's PUBLISHED shift
            org_b = generate_uuid7()
            org_b_worker = generate_uuid7()
            _seed_org_and_users(
                admin_dsn, org_id=org_b, users=[(org_b_worker, "Other Org Worker", Role.WORKER)]
            )
            org_b_tok = mint_test_token(user_id=org_b_worker, org_id=org_b, role=Role.WORKER)
            org_b_hdr = {"Authorization": f"Bearer {org_b_tok}"}
            assert (await client.get("/api/v1/shifts", headers=org_b_hdr)).json()["items"] == []
            assert (
                await client.post(f"/api/v1/shifts/{shift_a['id']}/claim", headers=org_b_hdr)
            ).status_code == 404

            # Audit logs contain all shift mutations
            audits = (await client.get("/api/v1/audit-logs?limit=50", headers=admin_hdr)).json()
            actions = {a["action"] for a in audits["items"]}
            assert {"shift.created", "shift.updated", "shift.published", "shift.assigned"}.issubset(
                actions
            )
    finally:
        engine = getattr(app.state, "db_engine", None)
        if engine is not None:
            await engine.dispose()
        redis_client = getattr(app.state, "redis_client", None)
        if redis_client is not None:
            await redis_client.aclose()


@pytest.mark.asyncio
async def test_concurrent_shift_claim_select_for_update_allows_exactly_one_winner(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    worker_ids = [generate_uuid7() for _ in range(8)]

    _seed_org_and_users(
        admin_dsn,
        org_id=org_id,
        users=[(admin_id, "Race Admin", Role.ORG_ADMIN)]
        + [(wid, f"Worker {idx}", Role.WORKER) for idx, wid in enumerate(worker_ids)],
    )

    settings = Settings(
        app_env="local",
        auth_mode="test_jwks",
        database_url=app_async_dsn,
        redis_url=REDIS_URL,
        langfuse_enabled=False,
    )
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)
    race_admin_tok = mint_test_token(user_id=admin_id, org_id=org_id, role=Role.ORG_ADMIN)
    admin_hdr = {"Authorization": f"Bearer {race_admin_tok}"}

    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            ct = (
                await client.post(
                    "/api/v1/client-tenants",
                    headers=admin_hdr,
                    json={"name": "Race Tenant", "slug": f"race-{org_id.hex[:6]}"},
                )
            ).json()
            site = (
                await client.post(
                    "/api/v1/work-sites",
                    headers=admin_hdr,
                    json={
                        "client_tenant_id": ct["id"],
                        "name": "Race Site",
                        "address": "99 Concurrency Blvd",
                        "latitude": 12.97,
                        "longitude": 77.59,
                        "radius_meters": 150,
                    },
                )
            ).json()
            starts_at = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
            ends_at = (datetime.now(UTC) + timedelta(hours=11)).isoformat()
            shift = (
                await client.post(
                    "/api/v1/shifts",
                    headers=admin_hdr,
                    json={
                        "work_site_id": site["id"],
                        "role_required": "Event Staff",
                        "starts_at": starts_at,
                        "ends_at": ends_at,
                        "pay_rate_cents": 2200,
                    },
                )
            ).json()
            await client.post(
                f"/api/v1/shifts/{shift['id']}/publish",
                headers=admin_hdr,
                json={"version": 1},
            )

            # Fire 8 concurrent claim requests from 8 different Workers simultaneously
            async def _attempt_claim(wid: uuid.UUID) -> tuple[uuid.UUID, httpx2.Response]:
                tok = mint_test_token(user_id=wid, org_id=org_id, role=Role.WORKER)
                res = await client.post(
                    f"/api/v1/shifts/{shift['id']}/claim",
                    headers={"Authorization": f"Bearer {tok}"},
                )
                return wid, res

            results = await asyncio.gather(*(_attempt_claim(wid) for wid in worker_ids))

            winners = [(wid, res) for wid, res in results if res.status_code == 200]
            conflicts = [(wid, res) for wid, res in results if res.status_code == 409]

            codes = [r.status_code for _, r in results]
            assert len(winners) == 1, f"Expected 1 winner, got {codes}"
            assert len(conflicts) == len(worker_ids) - 1

            winner_id, winner_res = winners[0]
            assert winner_res.json()["status"] == "ASSIGNED"
            assert winner_res.json()["assigned_worker_id"] == str(winner_id)

            # Confirm persisted state matches the sole winner
            final_shift = (
                await client.get(f"/api/v1/shifts/{shift['id']}", headers=admin_hdr)
            ).json()
            assert final_shift["status"] == "ASSIGNED"
            assert final_shift["assigned_worker_id"] == str(winner_id)

            # Confirm shift.claimed was audited once
            audits = (await client.get("/api/v1/audit-logs?limit=50", headers=admin_hdr)).json()
            claim_audits = [a for a in audits["items"] if a["action"] == "shift.claimed"]
            assert len(claim_audits) == 1
            assert claim_audits[0]["actor_user_id"] == str(winner_id)
    finally:
        engine = getattr(app.state, "db_engine", None)
        if engine is not None:
            await engine.dispose()
        redis_client = getattr(app.state, "redis_client", None)
        if redis_client is not None:
            await redis_client.aclose()
