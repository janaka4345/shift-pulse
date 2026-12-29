"""Real-PostgreSQL 18 + Redis integration tests for Client Tenants, Work Sites, and Scope Grants."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import httpx2
import psycopg
import pytest
import redis.asyncio as aioredis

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
    reason="Set TEST_POSTGRES_ADMIN_URL to run real-PostgreSQL tenancy integration tests.",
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
            (org_id, f"org_{org_id.hex}", f"Org {org_id.hex[:8]}", f"org-{org_id.hex}"),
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
                    f"{user_id.hex}@test.shiftpulse.io",
                    name,
                    role.value,
                ),
            )
        conn.commit()


@pytest.mark.asyncio
async def test_org_admin_crud_client_tenants_work_sites_and_audit_logs(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    _seed_org_and_users(admin_dsn, org_id=org_id, users=[(admin_id, "Admin One", Role.ORG_ADMIN)])

    settings = Settings(
        app_env="local",
        auth_mode="test_jwks",
        database_url=app_async_dsn,
        redis_url=REDIS_URL,
        langfuse_enabled=False,
    )
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)
    token = mint_test_token(user_id=admin_id, org_id=org_id, role=Role.ORG_ADMIN)
    headers = {"Authorization": f"Bearer {token}"}

    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            # 1. Create Client Tenant
            create_ct = await client.post(
                "/api/v1/client-tenants",
                headers=headers,
                json={"name": "Acme Retail", "slug": f"acme-{org_id.hex[:6]}"},
            )
            assert create_ct.status_code == 201, create_ct.text
            ct = create_ct.json()
            ct_id = ct["id"]
            assert ct["name"] == "Acme Retail"
            assert ct["is_active"] is True

            # 2. List & Get Client Tenant
            list_ct = await client.get("/api/v1/client-tenants", headers=headers)
            assert list_ct.status_code == 200
            assert [item["id"] for item in list_ct.json()["items"]] == [ct_id]

            # 3. Update Client Tenant
            patch_ct = await client.patch(
                f"/api/v1/client-tenants/{ct_id}",
                headers=headers,
                json={"name": "Acme Retail Holdings"},
            )
            assert patch_ct.status_code == 200
            assert patch_ct.json()["name"] == "Acme Retail Holdings"

            # 4. Create Work Site with circular Geofence
            create_site = await client.post(
                "/api/v1/work-sites",
                headers=headers,
                json={
                    "client_tenant_id": ct_id,
                    "name": "Downtown Flagship",
                    "address": "100 Main St, Bengaluru",
                    "timezone": "Asia/Kolkata",
                    "latitude": 12.9716,
                    "longitude": 77.5946,
                    "radius_meters": 150,
                },
            )
            assert create_site.status_code == 201, create_site.text
            site = create_site.json()
            site_id = site["id"]
            assert site["radius_meters"] == 150

            # 5. Update Work Site Geofence
            patch_site = await client.patch(
                f"/api/v1/work-sites/{site_id}",
                headers=headers,
                json={"radius_meters": 250},
            )
            assert patch_site.status_code == 200
            assert patch_site.json()["radius_meters"] == 250

            # 6. Deactivate Client Tenant -> rejects new Work Sites with 409 Conflict
            deactivate_ct = await client.post(
                f"/api/v1/client-tenants/{ct_id}/deactivate",
                headers=headers,
            )
            assert deactivate_ct.status_code == 200
            assert deactivate_ct.json()["is_active"] is False

            blocked_site = await client.post(
                "/api/v1/work-sites",
                headers=headers,
                json={
                    "client_tenant_id": ct_id,
                    "name": "Blocked Site",
                    "address": "1 Closed Way",
                    "latitude": 12.97,
                    "longitude": 77.59,
                    "radius_meters": 100,
                },
            )
            assert blocked_site.status_code == 409

            # 7. Verify append-only audit_logs recorded every mutation
            audit_res = await client.get("/api/v1/audit-logs?limit=50", headers=headers)
            assert audit_res.status_code == 200
            actions = {entry["action"] for entry in audit_res.json()["items"]}
            assert {
                "client_tenant.created",
                "client_tenant.updated",
                "client_tenant.deactivated",
                "work_site.created",
                "work_site.updated",
            }.issubset(actions)
    finally:
        engine = getattr(app.state, "db_engine", None)
        if engine is not None:
            await engine.dispose()
        redis_client = getattr(app.state, "redis_client", None)
        if redis_client is not None:
            await redis_client.aclose()


@pytest.mark.asyncio
async def test_site_manager_scope_grants_enforce_isolation_and_cache_in_redis(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    manager_id = generate_uuid7()
    _seed_org_and_users(
        admin_dsn,
        org_id=org_id,
        users=[
            (admin_id, "Admin Two", Role.ORG_ADMIN),
            (manager_id, "Site Manager One", Role.SITE_MANAGER),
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
    admin_token = mint_test_token(user_id=admin_id, org_id=org_id, role=Role.ORG_ADMIN)
    manager_token = mint_test_token(user_id=manager_id, org_id=org_id, role=Role.SITE_MANAGER)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    manager_headers = {"Authorization": f"Bearer {manager_token}"}

    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            # Create two Client Tenants and three Work Sites
            ct_a = (
                await client.post(
                    "/api/v1/client-tenants",
                    headers=admin_headers,
                    json={"name": "Client A", "slug": f"client-a-{org_id.hex[:6]}"},
                )
            ).json()
            ct_b = (
                await client.post(
                    "/api/v1/client-tenants",
                    headers=admin_headers,
                    json={"name": "Client B", "slug": f"client-b-{org_id.hex[:6]}"},
                )
            ).json()

            site_a1 = (
                await client.post(
                    "/api/v1/work-sites",
                    headers=admin_headers,
                    json={
                        "client_tenant_id": ct_a["id"],
                        "name": "Site A1",
                        "address": "1 A Way",
                        "latitude": 12.97,
                        "longitude": 77.59,
                        "radius_meters": 100,
                    },
                )
            ).json()
            site_a2 = (
                await client.post(
                    "/api/v1/work-sites",
                    headers=admin_headers,
                    json={
                        "client_tenant_id": ct_a["id"],
                        "name": "Site A2",
                        "address": "2 A Way",
                        "latitude": 12.98,
                        "longitude": 77.60,
                        "radius_meters": 100,
                    },
                )
            ).json()
            site_b1 = (
                await client.post(
                    "/api/v1/work-sites",
                    headers=admin_headers,
                    json={
                        "client_tenant_id": ct_b["id"],
                        "name": "Site B1",
                        "address": "1 B Way",
                        "latitude": 13.00,
                        "longitude": 77.62,
                        "radius_meters": 100,
                    },
                )
            ).json()

            # With zero grants, Site Manager sees 0 sites and gets 403 on direct access
            empty_list = await client.get("/api/v1/work-sites", headers=manager_headers)
            assert empty_list.status_code == 200
            assert empty_list.json()["items"] == []

            denied_get = await client.get(
                f"/api/v1/work-sites/{site_a1['id']}", headers=manager_headers
            )
            assert denied_get.status_code == 403

            # Grant specific site_a1 only (and verify duplicate grant returns 409)
            grant_a1 = await client.post(
                "/api/v1/scope-grants",
                headers=admin_headers,
                json={
                    "user_id": str(manager_id),
                    "client_tenant_id": ct_a["id"],
                    "work_site_id": site_a1["id"],
                },
            )
            assert grant_a1.status_code == 201, grant_a1.text
            grant_a1_id = grant_a1.json()["id"]

            dup_grant = await client.post(
                "/api/v1/scope-grants",
                headers=admin_headers,
                json={
                    "user_id": str(manager_id),
                    "client_tenant_id": ct_a["id"],
                    "work_site_id": site_a1["id"],
                },
            )
            assert dup_grant.status_code == 409

            # Site-scoped manager cannot create a new Work Site under ct_a
            denied_create_site = await client.post(
                "/api/v1/work-sites",
                headers=manager_headers,
                json={
                    "client_tenant_id": ct_a["id"],
                    "name": "Unauthorized Site",
                    "address": "9 Blocked St",
                    "latitude": 12.97,
                    "longitude": 77.59,
                    "radius_meters": 100,
                },
            )
            assert denied_create_site.status_code == 403

            # Site Manager can read & update site_a1, but NOT site_a2 or site_b1
            list_a1 = await client.get("/api/v1/work-sites", headers=manager_headers)
            assert [s["id"] for s in list_a1.json()["items"]] == [site_a1["id"]]

            ok_patch = await client.patch(
                f"/api/v1/work-sites/{site_a1['id']}",
                headers=manager_headers,
                json={"radius_meters": 180},
            )
            assert ok_patch.status_code == 200

            denied_a2 = await client.patch(
                f"/api/v1/work-sites/{site_a2['id']}",
                headers=manager_headers,
                json={"radius_meters": 180},
            )
            assert denied_a2.status_code == 403

            denied_b1 = await client.get(
                f"/api/v1/work-sites/{site_b1['id']}", headers=manager_headers
            )
            assert denied_b1.status_code == 403

            # If Redis is configured, verify 60s TTL cache key was populated
            if REDIS_URL:
                r = aioredis.from_url(REDIS_URL)
                try:
                    cache_key = f"shiftpulse:scope_grants:{org_id}:{manager_id}"
                    ttl = await r.ttl(cache_key)
                    assert 1 <= ttl <= 60
                finally:
                    await r.aclose()

            # Revoke site-specific grant and grant Client Tenant A wildcard (work_site_id=NULL)
            del_res = await client.delete(
                f"/api/v1/scope-grants/{grant_a1_id}", headers=admin_headers
            )
            assert del_res.status_code == 204

            grant_ct_a = await client.post(
                "/api/v1/scope-grants",
                headers=admin_headers,
                json={
                    "user_id": str(manager_id),
                    "client_tenant_id": ct_a["id"],
                    "work_site_id": None,
                },
            )
            assert grant_ct_a.status_code == 201

            # Now Site Manager sees both site_a1 and site_a2, still denied site_b1
            list_ct_a = await client.get("/api/v1/work-sites", headers=manager_headers)
            assert {s["id"] for s in list_ct_a.json()["items"]} == {site_a1["id"], site_a2["id"]}

            still_denied_b1 = await client.get(
                f"/api/v1/work-sites/{site_b1['id']}", headers=manager_headers
            )
            assert still_denied_b1.status_code == 403
    finally:
        engine = getattr(app.state, "db_engine", None)
        if engine is not None:
            await engine.dispose()
        redis_client = getattr(app.state, "redis_client", None)
        if redis_client is not None:
            await redis_client.aclose()
