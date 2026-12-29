"""Real-PostgreSQL 18 + Redis integration tests for after_commit events, SSE stream & Celery."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import uuid
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlparse, urlunparse

import httpx2
import psycopg
import pytest
import redis.asyncio as aioredis
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from shiftpulse_api.celery_app import (
    dispatch_exception_alert,
    record_operational_event,
)
from shiftpulse_api.config import Settings
from shiftpulse_api.main import create_app
from shiftpulse_api.shared.events import ops_history_key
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
    not (ADMIN_DB_URL and REDIS_URL),
    reason="Set TEST_POSTGRES_ADMIN_URL and TEST_REDIS_URL to run SSE & Celery integration tests.",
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
def migrated_db() -> tuple[str, str, str]:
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
    app_sync_dsn = _replace_credentials(sync_admin, APP_DB_USER, APP_DB_PASSWORD)
    app_async_dsn = app_sync_dsn.replace("postgresql://", "postgresql+psycopg://", 1)
    return sync_admin, app_sync_dsn, app_async_dsn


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
            (org_id, f"org_{org_id.hex}", f"SSE Org {org_id.hex[:8]}", f"sse-org-{org_id.hex}"),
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
                    f"{user_id.hex}@sse.shiftpulse.io",
                    name,
                    role.value,
                ),
            )
        conn.commit()


def _parse_sse_frames(raw_text: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip() or block.strip().startswith(":"):
            continue
        frame: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("id:"):
                frame["id"] = line.split(":", 1)[1].strip()
            elif line.startswith("event:"):
                frame["event"] = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                frame["data"] = json.loads(line.split(":", 1)[1].strip())
        if frame:
            frames.append(frame)
    return frames


@pytest.mark.asyncio
async def test_sse_stream_scope_filtering_last_event_id_replay_and_after_commit(
    migrated_db: tuple[str, str, str],
) -> None:
    admin_dsn, app_sync_dsn, app_async_dsn = migrated_db
    org_a = generate_uuid7()
    org_b = generate_uuid7()
    admin_a = generate_uuid7()
    admin_b = generate_uuid7()
    mgr_site1 = generate_uuid7()
    worker_a = generate_uuid7()

    _seed_org_and_users(
        admin_dsn,
        org_id=org_a,
        users=[
            (admin_a, "Admin A", Role.ORG_ADMIN),
            (mgr_site1, "Site 1 Mgr", Role.SITE_MANAGER),
            (worker_a, "Worker A", Role.WORKER),
        ],
    )
    _seed_org_and_users(
        admin_dsn,
        org_id=org_b,
        users=[(admin_b, "Admin B", Role.ORG_ADMIN)],
    )

    settings = Settings(
        app_env="local",
        auth_mode="test_jwks",
        allow_software_device_keys=True,
        database_url=app_async_dsn,
        database_sync_url=app_sync_dsn,
        redis_url=REDIS_URL,
        langfuse_enabled=False,
    )
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)

    admin_a_token = mint_test_token(user_id=admin_a, org_id=org_a, role=Role.ORG_ADMIN)
    admin_b_token = mint_test_token(user_id=admin_b, org_id=org_b, role=Role.ORG_ADMIN)
    mgr_token = mint_test_token(user_id=mgr_site1, org_id=org_a, role=Role.SITE_MANAGER)
    worker_token = mint_test_token(user_id=worker_a, org_id=org_a, role=Role.WORKER)

    private_pem, public_pem = _generate_ec_p256_keypair()
    now = datetime.now(UTC).replace(microsecond=0)

    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # Worker is denied SSE Command Center stream
        worker_sse = await client.get(
            "/api/v1/ops/stream",
            headers={"Authorization": f"Bearer {worker_token}"},
        )
        assert worker_sse.status_code == 403

        # Setup Org A with two sites: Site 1 (in scope for mgr_site1) and Site 2 (out of scope)
        tenant_a = (
            await client.post(
                "/api/v1/client-tenants",
                headers={"Authorization": f"Bearer {admin_a_token}"},
                json={"name": "Live Ops Co", "slug": f"liveops-{org_a.hex[:6]}"},
            )
        ).json()["id"]
        site1_id = (
            await client.post(
                "/api/v1/work-sites",
                headers={"Authorization": f"Bearer {admin_a_token}"},
                json={
                    "client_tenant_id": tenant_a,
                    "name": "Site 1",
                    "address": "1 Live Way",
                    "latitude": 37.7749,
                    "longitude": -122.4194,
                    "radius_meters": 100,
                },
            )
        ).json()["id"]
        site2_id = (
            await client.post(
                "/api/v1/work-sites",
                headers={"Authorization": f"Bearer {admin_a_token}"},
                json={
                    "client_tenant_id": tenant_a,
                    "name": "Site 2",
                    "address": "2 Live Way",
                    "latitude": 37.7749,
                    "longitude": -122.4194,
                    "radius_meters": 100,
                },
            )
        ).json()["id"]
        await client.post(
            "/api/v1/scope-grants",
            headers={"Authorization": f"Bearer {admin_a_token}"},
            json={
                "user_id": str(mgr_site1),
                "client_tenant_id": tenant_a,
                "work_site_id": site1_id,
            },
        )

        # Create Shift on Site 1 (event 1) and Shift on Site 2 (event 2)
        shift1_id = (
            await client.post(
                "/api/v1/shifts",
                headers={"Authorization": f"Bearer {admin_a_token}"},
                json={
                    "work_site_id": site1_id,
                    "role_required": "Guard",
                    "starts_at": now.isoformat(),
                    "ends_at": (now + timedelta(hours=4)).isoformat(),
                    "pay_rate_cents": 2200,
                },
            )
        ).json()["id"]
        await client.post(
            "/api/v1/shifts",
            headers={"Authorization": f"Bearer {admin_a_token}"},
            json={
                "work_site_id": site2_id,
                "role_required": "Guard",
                "starts_at": now.isoformat(),
                "ends_at": (now + timedelta(hours=4)).isoformat(),
                "pay_rate_cents": 2200,
            },
        )

        # Rolled-back write (stale version 99 -> 409) must NOT publish an event
        r_client = aioredis.from_url(REDIS_URL, encoding="utf-8", decode_responses=True)
        try:
            before_count = await cast(Awaitable[int], r_client.llen(ops_history_key(org_a)))
            stale_resp = await client.post(
                f"/api/v1/shifts/{shift1_id}/publish",
                headers={"Authorization": f"Bearer {admin_a_token}"},
                json={"version": 99},
            )
            assert stale_resp.status_code == 409
            after_count = await cast(Awaitable[int], r_client.llen(ops_history_key(org_a)))
            assert after_count == before_count
        finally:
            await r_client.aclose()

        # Assign Shift 1 to Worker A -> publishes event 3 (on Site 1)
        await client.post(
            f"/api/v1/shifts/{shift1_id}/assign",
            headers={"Authorization": f"Bearer {admin_a_token}"},
            json={"version": 1, "worker_id": str(worker_a)},
        )

        # Replay from beginning ("0") for scoped Site Manager -> must ONLY see Site 1 events!
        mgr_replay = await client.get(
            "/api/v1/ops/stream?max_events=2",
            headers={
                "Authorization": f"Bearer {mgr_token}",
                "Last-Event-ID": "00000000-0000-0000-0000-000000000000",
            },
        )
        assert mgr_replay.status_code == 200
        assert mgr_replay.headers["content-type"].startswith("text/event-stream")
        mgr_frames = _parse_sse_frames(mgr_replay.text)
        assert len(mgr_frames) == 2
        assert all(f["data"]["work_site_id"] == site1_id for f in mgr_frames)
        last_seen_id = mgr_frames[-1]["id"]

        # Org B admin must see ZERO Org A events (strict tenant isolation)
        org_b_replay = await client.get(
            "/api/v1/ops/stream?max_events=1&idle_timeout_seconds=0.3",
            headers={
                "Authorization": f"Bearer {admin_b_token}",
                "Last-Event-ID": "00000000-0000-0000-0000-000000000000",
            },
        )
        assert org_b_replay.status_code == 200
        assert _parse_sse_frames(org_b_replay.text) == []

        # Trigger an exception on Shift 1 -> publishes exception.flagged after commit
        dev_id = uuid.UUID(
            (
                await client.post(
                    "/api/v1/devices",
                    headers={"Authorization": f"Bearer {worker_token}"},
                    json={
                        "device_identifier": "sse-device-1",
                        "platform": "android",
                        "public_key_pem": public_pem,
                        "storage_mode": "software_test",
                    },
                )
            ).json()["id"]
        )
        ev_id = generate_uuid7()
        payload = canonical_attendance_payload(
            event_id=ev_id,
            shift_id=uuid.UUID(shift1_id),
            event_type=AttendanceEventType.CHECK_IN,
            client_recorded_at=now,
            monotonic_uptime_ms=1000,
            lat=37.7900,
            lng=-122.4194,
            accuracy_meters=10.0,
            biometric_verified=True,
            device_id=dev_id,
            exception_note="Outside geofence",
        )
        sig = sign_ec_p256_payload(private_key_pem=private_pem, payload=payload)
        sync_resp = await client.post(
            "/api/v1/sync/attendance",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={
                "events": [
                    {
                        "event_id": str(ev_id),
                        "shift_id": shift1_id,
                        "event_type": "CHECK_IN",
                        "client_recorded_at": now.isoformat(),
                        "monotonic_uptime_ms": 1000,
                        "lat": 37.7900,
                        "lng": -122.4194,
                        "accuracy_meters": 10.0,
                        "biometric_verified": True,
                        "device_id": str(dev_id),
                        "signature": sig,
                        "exception_note": "Outside geofence",
                    }
                ]
            },
        )
        assert sync_resp.status_code == 200
        att_ev_id = sync_resp.json()["results"][0]["attendance_event_id"]

        # Reconnect with Last-Event-ID = last_seen_id -> receives ONLY the new exception event
        reconnect_resp = await client.get(
            "/api/v1/ops/stream?max_events=1",
            headers={
                "Authorization": f"Bearer {mgr_token}",
                "Last-Event-ID": last_seen_id,
            },
        )
        assert reconnect_resp.status_code == 200
        new_frames = _parse_sse_frames(reconnect_resp.text)
        assert len(new_frames) == 1
        assert new_frames[0]["event"] == "exception.flagged"
        assert new_frames[0]["data"]["shift_id"] == shift1_id
        assert new_frames[0]["id"] > last_seen_id

        # Verify Celery operational tasks execute cleanly using sync psycopg 3 + RLS
        os.environ["DATABASE_SYNC_URL"] = app_sync_dsn
        op_result = record_operational_event.run(
            org_id=str(org_a),
            event_type="exception.flagged",
            resource_type="attendance_event",
            resource_id=att_ev_id,
        )
        assert op_result["verified"] is True
        assert op_result["org_id"] == str(org_a)

        alert_result = dispatch_exception_alert.run(
            org_id=str(org_a),
            shift_id=shift1_id,
            attendance_event_id=att_ev_id,
            reasons=["geofence_out_of_range"],
        )
        assert alert_result["dispatched"] is True
        assert alert_result["shift_status"] == "EXCEPTION_REVIEW"
        assert alert_result["work_site_id"] == site1_id

        # Avoid unused import lint warning on asyncio if needed
        await asyncio.sleep(0)
