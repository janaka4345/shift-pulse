"""Real-PostgreSQL 18 tests for Shift approval, Exception Review resolution & Timesheets."""

from __future__ import annotations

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
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from shiftpulse_api.config import Settings
from shiftpulse_api.main import create_app
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.attendance.domain import (
    AttendanceEventType,
    canonical_attendance_payload,
    sign_ec_p256_payload,
)
from shiftpulse_api.slices.identity.domain import Role
from shiftpulse_api.slices.identity.jwks import mint_test_token

API_ROOT = Path(__file__).resolve().parents[1]
ADMIN_DB_URL = os.environ.get("TEST_POSTGRES_ADMIN_URL", "")
REDIS_URL = os.environ.get("TEST_REDIS_URL", "")
APP_DB_USER = os.environ.get("TEST_POSTGRES_APP_USER", "shiftpulse_app")
APP_DB_PASSWORD = os.environ.get("TEST_POSTGRES_APP_PASSWORD", "shiftpulse-app-local-password")

pytestmark = pytest.mark.skipif(
    not ADMIN_DB_URL,
    reason="Set TEST_POSTGRES_ADMIN_URL to run real-PostgreSQL timesheets integration tests.",
)


def _replace_credentials(dsn: str, username: str, password: str) -> str:
    parsed = urlparse(dsn)
    host_port = parsed.hostname or "127.0.0.1"
    if parsed.port:
        host_port = f"{host_port}:{parsed.port}"
    return urlunparse(parsed._replace(netloc=f"{username}:{password}@{host_port}"))


def _generate_ec_p256_keypair() -> tuple[str, str]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    public_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return private_pem, public_pem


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
            (org_id, f"org_{org_id.hex}", f"TS Org {org_id.hex[:8]}", f"ts-org-{org_id.hex}"),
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
                    f"{user_id.hex}@ts.shiftpulse.io",
                    name,
                    role.value,
                ),
            )
        conn.commit()


def _signed_event(
    *,
    private_pem: str,
    shift_id: uuid.UUID,
    event_type: AttendanceEventType,
    recorded_at: datetime,
    device_id: uuid.UUID,
    lat: float | None = 37.7749,
    lng: float | None = -122.4194,
    accuracy_meters: float | None = 12.0,
) -> dict[str, object]:
    event_id = generate_uuid7()
    payload = canonical_attendance_payload(
        event_id=event_id,
        shift_id=shift_id,
        event_type=event_type,
        client_recorded_at=recorded_at,
        monotonic_uptime_ms=10000,
        lat=lat,
        lng=lng,
        accuracy_meters=accuracy_meters,
        biometric_verified=True,
        device_id=device_id,
        exception_note=None,
    )
    sig = sign_ec_p256_payload(private_key_pem=private_pem, payload=payload)
    return {
        "event_id": str(event_id),
        "shift_id": str(shift_id),
        "event_type": event_type.value,
        "client_recorded_at": recorded_at.isoformat(),
        "monotonic_uptime_ms": 10000,
        "lat": lat,
        "lng": lng,
        "accuracy_meters": accuracy_meters,
        "biometric_verified": True,
        "device_id": str(device_id),
        "signature": sig,
    }


@pytest.mark.asyncio
async def test_completed_shift_approval_exception_resolution_scope_and_optimistic_locking(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    dispatcher_id = generate_uuid7()
    site_mgr_in = generate_uuid7()
    site_mgr_out = generate_uuid7()
    worker_id = generate_uuid7()

    _seed_org_and_users(
        admin_dsn,
        org_id=org_id,
        users=[
            (admin_id, "Org Admin", Role.ORG_ADMIN),
            (dispatcher_id, "Ops Dispatcher", Role.OPS_DISPATCHER),
            (site_mgr_in, "In-Scope Site Manager", Role.SITE_MANAGER),
            (site_mgr_out, "Out-of-Scope Site Manager", Role.SITE_MANAGER),
            (worker_id, "Field Worker", Role.WORKER),
        ],
    )

    settings = Settings(
        app_env="local",
        auth_mode="test_jwks",
        allow_software_device_keys=True,
        database_url=app_async_dsn,
        redis_url=REDIS_URL,
        langfuse_enabled=False,
    )
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)

    admin_token = mint_test_token(user_id=admin_id, org_id=org_id, role=Role.ORG_ADMIN)
    dispatcher_token = mint_test_token(
        user_id=dispatcher_id, org_id=org_id, role=Role.OPS_DISPATCHER
    )
    mgr_in_token = mint_test_token(user_id=site_mgr_in, org_id=org_id, role=Role.SITE_MANAGER)
    mgr_out_token = mint_test_token(user_id=site_mgr_out, org_id=org_id, role=Role.SITE_MANAGER)
    worker_token = mint_test_token(user_id=worker_id, org_id=org_id, role=Role.WORKER)

    private_pem, public_pem = _generate_ec_p256_keypair()
    now = datetime.now(UTC).replace(microsecond=0)
    starts_at = now - timedelta(hours=8)
    ends_at = now

    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        tenant_id = (
            await client.post(
                "/api/v1/client-tenants",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"name": "Apex Logistics", "slug": f"apex-{org_id.hex[:6]}"},
            )
        ).json()["id"]
        site_id = (
            await client.post(
                "/api/v1/work-sites",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "client_tenant_id": tenant_id,
                    "name": "Hub Alpha",
                    "address": "100 Main St",
                    "latitude": 37.7749,
                    "longitude": -122.4194,
                    "radius_meters": 150,
                },
            )
        ).json()["id"]

        # Grant site_mgr_in access to site_id (site_mgr_out has NO grant)
        grant_resp = await client.post(
            "/api/v1/scope-grants",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "user_id": str(site_mgr_in),
                "client_tenant_id": tenant_id,
                "work_site_id": site_id,
            },
        )
        assert grant_resp.status_code == 201

        device_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/devices",
                    headers={"Authorization": f"Bearer {worker_token}"},
                    json={
                        "device_identifier": "pixel-ts-01",
                        "platform": "android",
                        "public_key_pem": public_pem,
                        "storage_mode": "software_test",
                    },
                )
            ).json()["id"]
        )

        # --- Flow A: Clean COMPLETED Shift -> APPROVED by scoped Site Manager ---
        shift_clean_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/shifts",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={
                        "work_site_id": site_id,
                        "role_required": "Loader",
                        "starts_at": starts_at.isoformat(),
                        "ends_at": ends_at.isoformat(),
                        "pay_rate_cents": 2500,
                    },
                )
            ).json()["id"]
        )
        await client.post(
            f"/api/v1/shifts/{shift_clean_id}/assign",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"version": 1, "worker_id": str(worker_id)},
        )
        sync_clean = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={
                "events": [
                    _signed_event(
                        private_pem=private_pem,
                        shift_id=shift_clean_id,
                        event_type=AttendanceEventType.CHECK_IN,
                        recorded_at=starts_at,
                        device_id=device_id,
                    ),
                    _signed_event(
                        private_pem=private_pem,
                        shift_id=shift_clean_id,
                        event_type=AttendanceEventType.CHECK_OUT,
                        recorded_at=ends_at,
                        device_id=device_id,
                    ),
                ]
            },
        )
        assert sync_clean.status_code == 200
        ts_id = sync_clean.json()["results"][1]["timesheet_id"]
        assert ts_id is not None

        # Shift version is now 4 (create=1, assign=2, check_in=3, check_out=4)
        # Out-of-scope Site Manager is denied (403)
        denied = await client.post(
            f"/api/v1/shifts/{shift_clean_id}/approve",
            headers={"Authorization": f"Bearer {mgr_out_token}"},
            json={"shift_version": 4},
        )
        assert denied.status_code == 403

        # Stale shift_version returns 409 Conflict
        stale = await client.post(
            f"/api/v1/shifts/{shift_clean_id}/approve",
            headers={"Authorization": f"Bearer {mgr_in_token}"},
            json={"shift_version": 1},
        )
        assert stale.status_code == 409

        # Scoped Site Manager approves COMPLETED -> APPROVED with 30m unpaid break
        approved = await client.post(
            f"/api/v1/shifts/{shift_clean_id}/approve",
            headers={"Authorization": f"Bearer {mgr_in_token}"},
            json={
                "shift_version": 4,
                "timesheet_version": 1,
                "unpaid_break_minutes": 30,
                "resolution_note": "Standard 30m lunch break verified",
            },
        )
        assert approved.status_code == 200
        body = approved.json()
        assert body["shift_status"] == "APPROVED"
        assert body["shift_version"] == 5
        assert body["timesheet"]["status"] == "APPROVED"
        assert body["timesheet"]["payable_minutes"] == 450
        assert body["timesheet"]["payable_hours"] == "7.50"
        assert body["timesheet"]["gross_pay_cents"] == 18750
        assert body["timesheet"]["version"] == 2

        # --- Flow B: EXCEPTION_REVIEW Shift -> Resolved & APPROVED by Ops Dispatcher ---
        shift_exc_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/shifts",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={
                        "work_site_id": site_id,
                        "role_required": "Loader",
                        "starts_at": starts_at.isoformat(),
                        "ends_at": ends_at.isoformat(),
                        "pay_rate_cents": 3000,
                    },
                )
            ).json()["id"]
        )
        await client.post(
            f"/api/v1/shifts/{shift_exc_id}/assign",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"version": 1, "worker_id": str(worker_id)},
        )
        # Out-of-geofence check-in routes Shift to EXCEPTION_REVIEW (version becomes 3)
        sync_exc = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={
                "events": [
                    _signed_event(
                        private_pem=private_pem,
                        shift_id=shift_exc_id,
                        event_type=AttendanceEventType.CHECK_IN,
                        recorded_at=starts_at,
                        device_id=device_id,
                        lat=37.7900,
                        lng=-122.4194,
                    )
                ]
            },
        )
        assert sync_exc.status_code == 200
        assert sync_exc.json()["results"][0]["shift_status"] == "EXCEPTION_REVIEW"

        # Ops Dispatcher resolves EXCEPTION_REVIEW -> APPROVED & creates derived Timesheet
        resolved = await client.post(
            f"/api/v1/exceptions/{shift_exc_id}/resolve",
            headers={"Authorization": f"Bearer {dispatcher_token}"},
            json={
                "shift_version": 3,
                "check_in_at": starts_at.isoformat(),
                "check_out_at": (starts_at + timedelta(hours=6)).isoformat(),
                "unpaid_break_minutes": 0,
                "resolution_note": "Supervisor confirmed on-site arrival despite indoor GPS drift",
            },
        )
        assert resolved.status_code == 200
        res_body = resolved.json()
        assert res_body["shift_status"] == "APPROVED"
        assert res_body["shift_version"] == 4
        assert res_body["timesheet"]["status"] == "APPROVED"
        assert res_body["timesheet"]["payable_minutes"] == 360
        assert res_body["timesheet"]["gross_pay_cents"] == 18000

        # Worker can list their own Timesheets
        worker_ts = await client.get(
            "/api/v1/timesheets",
            headers={"Authorization": f"Bearer {worker_token}"},
        )
        assert worker_ts.status_code == 200
        assert len(worker_ts.json()["items"]) == 2

        # Out-of-scope Site Manager sees 0 timesheets
        out_ts = await client.get(
            "/api/v1/timesheets",
            headers={"Authorization": f"Bearer {mgr_out_token}"},
        )
        assert out_ts.status_code == 200
        assert out_ts.json()["items"] == []

        # Audit logs recorded both approval and exception resolution
        audits = await client.get(
            "/api/v1/audit-logs",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert audits.status_code == 200
        actions = {entry["action"] for entry in audits.json()["items"]}
        assert "shift.approved" in actions
        assert "exception.resolved" in actions
