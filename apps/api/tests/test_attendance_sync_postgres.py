"""Real-PostgreSQL 18 integration tests for device enrollment and offline attendance sync."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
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
    reason="Set TEST_POSTGRES_ADMIN_URL to run real-PostgreSQL attendance sync tests.",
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
            (org_id, f"org_{org_id.hex}", f"Sync Org {org_id.hex[:8]}", f"sync-org-{org_id.hex}"),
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
                    f"{user_id.hex}@sync.shiftpulse.io",
                    name,
                    role.value,
                ),
            )
        conn.commit()


def _build_signed_event(
    *,
    private_pem: str,
    event_id: uuid.UUID,
    shift_id: uuid.UUID,
    event_type: AttendanceEventType,
    client_recorded_at: datetime,
    device_id: uuid.UUID,
    lat: float | None = 37.7749,
    lng: float | None = -122.4194,
    accuracy_meters: float | None = 15.0,
    biometric_verified: bool = True,
    monotonic_uptime_ms: int = 50000,
    exception_note: str | None = None,
    is_online: bool = False,
) -> dict[str, Any]:
    payload = canonical_attendance_payload(
        event_id=event_id,
        shift_id=shift_id,
        event_type=event_type,
        client_recorded_at=client_recorded_at,
        monotonic_uptime_ms=monotonic_uptime_ms,
        lat=lat,
        lng=lng,
        accuracy_meters=accuracy_meters,
        biometric_verified=biometric_verified,
        device_id=device_id,
        exception_note=exception_note,
    )
    signature = sign_ec_p256_payload(private_key_pem=private_pem, payload=payload)
    return {
        "event_id": str(event_id),
        "shift_id": str(shift_id),
        "event_type": event_type.value,
        "client_recorded_at": client_recorded_at.isoformat(),
        "monotonic_uptime_ms": monotonic_uptime_ms,
        "lat": lat,
        "lng": lng,
        "accuracy_meters": accuracy_meters,
        "biometric_verified": biometric_verified,
        "device_id": str(device_id),
        "signature": signature,
        "exception_note": exception_note,
        "is_online": is_online,
    }


@pytest.mark.asyncio
async def test_device_enrollment_clean_sync_idempotency_and_timesheet_derivation(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    worker_id = generate_uuid7()
    _seed_org_and_users(
        admin_dsn,
        org_id=org_id,
        users=[
            (admin_id, "Org Admin", Role.ORG_ADMIN),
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
    worker_token = mint_test_token(user_id=worker_id, org_id=org_id, role=Role.WORKER)

    private_pem, public_pem = _generate_ec_p256_keypair()

    now = datetime.now(UTC).replace(microsecond=0)
    starts_at = now - timedelta(hours=8)
    ends_at = now

    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # Setup Client Tenant, Work Site, and ASSIGNED Shift
        t_resp = await client.post(
            "/api/v1/client-tenants",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"name": "Harbor Retail", "slug": f"harbor-{org_id.hex[:6]}"},
        )
        assert t_resp.status_code == 201
        tenant_id = t_resp.json()["id"]

        s_resp = await client.post(
            "/api/v1/work-sites",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "client_tenant_id": tenant_id,
                "name": "Pier 14 Warehouse",
                "address": "14 Embarcadero, San Francisco, CA",
                "latitude": 37.7749,
                "longitude": -122.4194,
                "radius_meters": 150,
            },
        )
        assert s_resp.status_code == 201
        site_id = s_resp.json()["id"]

        shift_resp = await client.post(
            "/api/v1/shifts",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "work_site_id": site_id,
                "role_required": "Forklift Operator",
                "starts_at": starts_at.isoformat(),
                "ends_at": ends_at.isoformat(),
                "pay_rate_cents": 2500,
            },
        )
        assert shift_resp.status_code == 201
        shift_id = uuid.UUID(shift_resp.json()["id"])

        assign_resp = await client.post(
            f"/api/v1/shifts/{shift_id}/assign",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"version": 1, "worker_id": str(worker_id)},
        )
        assert assign_resp.status_code == 200
        assert assign_resp.json()["status"] == "ASSIGNED"

        # 1. Worker enrolls device key
        dev_resp = await client.post(
            "/api/v1/devices",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={
                "device_identifier": "pixel-9-pro-001",
                "platform": "android",
                "public_key_pem": public_pem,
                "storage_mode": "software_test",
            },
        )
        assert dev_resp.status_code == 201
        device_id = uuid.UUID(dev_resp.json()["id"])

        # 2. Submit CHECK_IN + CHECK_OUT offline batch -> IN_PROGRESS -> COMPLETED + Timesheet
        ev_in_id = generate_uuid7()
        ev_out_id = generate_uuid7()
        ev_in = _build_signed_event(
            private_pem=private_pem,
            event_id=ev_in_id,
            shift_id=shift_id,
            event_type=AttendanceEventType.CHECK_IN,
            client_recorded_at=starts_at,
            device_id=device_id,
        )
        ev_out = _build_signed_event(
            private_pem=private_pem,
            event_id=ev_out_id,
            shift_id=shift_id,
            event_type=AttendanceEventType.CHECK_OUT,
            client_recorded_at=ends_at,
            device_id=device_id,
        )
        sync_resp = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={"events": [ev_in, ev_out]},
        )
        assert sync_resp.status_code == 200
        results = sync_resp.json()["results"]
        assert len(results) == 2
        assert results[0]["status"] == "accepted"
        assert results[0]["shift_status"] == "IN_PROGRESS"
        assert results[0]["timesheet_id"] is None
        assert results[1]["status"] == "accepted"
        assert results[1]["shift_status"] == "COMPLETED"
        assert results[1]["timesheet_id"] is not None
        assert results[1]["client_recorded_at"] is not None
        assert results[1]["server_received_at"] is not None

        # 3. Replay identical batch -> 200 OK with 'duplicate' for both events
        replay_resp = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={"events": [ev_in, ev_out]},
        )
        assert replay_resp.status_code == 200
        replay_results = replay_resp.json()["results"]
        assert [r["status"] for r in replay_results] == ["duplicate", "duplicate"]

        # 4. Tampered signature is rejected with 403
        tampered = dict(ev_in)
        tampered["event_id"] = str(generate_uuid7())
        tampered_resp = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={"events": [tampered]},
        )
        assert tampered_resp.status_code == 403

        # 5. Verify attendance_events is strictly append-only for app_role
        app_sync_dsn = _replace_credentials(admin_dsn, APP_DB_USER, APP_DB_PASSWORD)
        with psycopg.connect(app_sync_dsn) as conn, conn.cursor() as cur:
            cur.execute("SELECT set_config('app.org_id', %s, true)", (str(org_id),))
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                cur.execute("DELETE FROM attendance_events")
            conn.rollback()


@pytest.mark.asyncio
async def test_conflicts_route_to_exception_review_without_overwriting_reassigned_shift(
    migrated_db: tuple[str, str],
) -> None:
    admin_dsn, app_async_dsn = migrated_db
    org_id = generate_uuid7()
    admin_id = generate_uuid7()
    worker_a = generate_uuid7()
    worker_b = generate_uuid7()
    _seed_org_and_users(
        admin_dsn,
        org_id=org_id,
        users=[
            (admin_id, "Org Admin", Role.ORG_ADMIN),
            (worker_a, "Worker A", Role.WORKER),
            (worker_b, "Worker B", Role.WORKER),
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
    worker_a_token = mint_test_token(user_id=worker_a, org_id=org_id, role=Role.WORKER)

    private_pem, public_pem = _generate_ec_p256_keypair()
    now = datetime.now(UTC).replace(microsecond=0)

    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        t_id = (
            await client.post(
                "/api/v1/client-tenants",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"name": "Conflict Co", "slug": f"conflict-{org_id.hex[:6]}"},
            )
        ).json()["id"]
        site_id = (
            await client.post(
                "/api/v1/work-sites",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "client_tenant_id": t_id,
                    "name": "Dock 9",
                    "address": "9 Dock Rd",
                    "latitude": 37.7749,
                    "longitude": -122.4194,
                    "radius_meters": 100,
                },
            )
        ).json()["id"]

        # Shift 1: assigned to Worker A -> out-of-geofence punch routes to EXCEPTION_REVIEW
        shift1_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/shifts",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={
                        "work_site_id": site_id,
                        "role_required": "Picker",
                        "starts_at": now.isoformat(),
                        "ends_at": (now + timedelta(hours=4)).isoformat(),
                        "pay_rate_cents": 2000,
                    },
                )
            ).json()["id"]
        )
        await client.post(
            f"/api/v1/shifts/{shift1_id}/assign",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"version": 1, "worker_id": str(worker_a)},
        )

        # Shift 2: assigned to Worker B (simulates reassigned shift before Worker A syncs)
        shift2_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/shifts",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={
                        "work_site_id": site_id,
                        "role_required": "Picker",
                        "starts_at": now.isoformat(),
                        "ends_at": (now + timedelta(hours=4)).isoformat(),
                        "pay_rate_cents": 2000,
                    },
                )
            ).json()["id"]
        )
        await client.post(
            f"/api/v1/shifts/{shift2_id}/assign",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"version": 1, "worker_id": str(worker_b)},
        )

        device_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/devices",
                    headers={"Authorization": f"Bearer {worker_a_token}"},
                    json={
                        "device_identifier": "iphone-16-a",
                        "platform": "ios",
                        "public_key_pem": public_pem,
                        "storage_mode": "software_test",
                    },
                )
            ).json()["id"]
        )

        # Out-of-geofence on Shift 1 + stale punch on Shift 2 (assigned to Worker B)
        ev1 = _build_signed_event(
            private_pem=private_pem,
            event_id=generate_uuid7(),
            shift_id=shift1_id,
            event_type=AttendanceEventType.CHECK_IN,
            client_recorded_at=now,
            device_id=device_id,
            lat=37.7850,  # > 1km away
            lng=-122.4194,
            accuracy_meters=20.0,
            exception_note="GPS drifted inside stockroom",
        )
        ev2 = _build_signed_event(
            private_pem=private_pem,
            event_id=generate_uuid7(),
            shift_id=shift2_id,
            event_type=AttendanceEventType.CHECK_IN,
            client_recorded_at=now,
            device_id=device_id,
        )

        resp = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_a_token}"},
            json={"events": [ev1, ev2]},
        )
        assert resp.status_code == 200
        res = resp.json()["results"]
        assert res[0]["status"] == "conflict_flagged"
        assert "geofence_out_of_range" in res[0]["reasons"]
        assert res[0]["shift_status"] == "EXCEPTION_REVIEW"

        assert res[1]["status"] == "conflict_flagged"
        assert "shift_reassigned" in res[1]["reasons"]
        # Live Shift 2 must NOT be overwritten — still ASSIGNED to Worker B!
        assert res[1]["shift_status"] == "ASSIGNED"

        # Worker B cannot replay Worker A's event_id to disclose Worker A's event metadata
        worker_b_token = mint_test_token(user_id=worker_b, org_id=org_id, role=Role.WORKER)
        priv_b, pub_b = _generate_ec_p256_keypair()
        dev_b_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/devices",
                    headers={"Authorization": f"Bearer {worker_b_token}"},
                    json={
                        "device_identifier": "pixel-b-01",
                        "platform": "android",
                        "public_key_pem": pub_b,
                        "storage_mode": "software_test",
                    },
                )
            ).json()["id"]
        )
        replay_other_worker = _build_signed_event(
            private_pem=priv_b,
            event_id=uuid.UUID(ev1["event_id"]),
            shift_id=shift2_id,
            event_type=AttendanceEventType.CHECK_IN,
            client_recorded_at=now,
            device_id=dev_b_id,
        )
        leak_resp = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_b_token}"},
            json={"events": [replay_other_worker]},
        )
        assert leak_resp.status_code == 403

        shift2_get = await client.get(
            f"/api/v1/shifts/{shift2_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert shift2_get.status_code == 200
        assert shift2_get.json()["status"] == "ASSIGNED"
        assert shift2_get.json()["assigned_worker_id"] == str(worker_b)
