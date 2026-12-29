"""Celery operational application and sync psycopg 3 tasks (`default`, `notifications`)."""

from __future__ import annotations

import logging
import os
from typing import Any

import psycopg
from celery import Celery

from shiftpulse_api.config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

celery_app = Celery(
    "shiftpulse",
    broker=settings.celery_broker_url or "redis://redis:6379/1",
    backend=settings.celery_result_backend or "redis://redis:6379/2",
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue="default",
    task_routes={
        "shiftpulse.ops.*": {"queue": "default"},
        "shiftpulse.notifications.*": {"queue": "notifications"},
    },
    worker_prefetch_multiplier=1,
    beat_schedule_filename="/tmp/celerybeat-schedule",
)


def _resolve_sync_dsn() -> str:
    raw = os.environ.get("DATABASE_SYNC_URL") or get_settings().database_sync_url
    if not raw:
        raw = os.environ.get("DATABASE_URL") or get_settings().database_url
    if not raw:
        raise RuntimeError("DATABASE_SYNC_URL is not configured for Celery operational tasks.")
    return raw.replace("postgresql+psycopg://", "postgresql://", 1)


def enqueue_operational_task(
    task_name: str,
    *,
    queue: str = "default",
    kwargs: dict[str, Any] | None = None,
) -> None:
    """Best-effort dispatch of a Celery operational task after DB commit."""
    broker_url = os.environ.get("CELERY_BROKER_URL") or get_settings().celery_broker_url
    if not broker_url:
        return
    try:
        celery_app.send_task(task_name, kwargs=kwargs or {}, queue=queue)
    except Exception:
        logger.warning("Failed to enqueue Celery task '%s' on queue '%s'", task_name, queue)


@celery_app.task(name="shiftpulse.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    return "pong"


@celery_app.task(  # type: ignore[untyped-decorator]
    name="shiftpulse.ops.record_operational_event",
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(psycopg.OperationalError, ConnectionError),
    retry_backoff=True,
    max_retries=5,
)
def record_operational_event(
    *,
    org_id: str,
    event_type: str,
    resource_type: str,
    resource_id: str,
) -> dict[str, Any]:
    """Verify a committed operational resource exists under RLS using sync psycopg 3."""
    table_map = {
        "shift": "shifts",
        "attendance_event": "attendance_events",
        "timesheet": "timesheets",
    }
    table_name = table_map.get(resource_type)
    if table_name is None:
        return {
            "verified": False,
            "org_id": org_id,
            "event_type": event_type,
            "resource_type": resource_type,
            "resource_id": resource_id,
        }

    dsn = _resolve_sync_dsn()
    with psycopg.connect(dsn, connect_timeout=5) as conn, conn.cursor() as cur:
        cur.execute("SELECT set_config('app.org_id', %s, true)", (org_id,))
        cur.execute(f"SELECT id FROM {table_name} WHERE id = %s", (resource_id,))
        row = cur.fetchone()
    return {
        "verified": row is not None,
        "org_id": org_id,
        "event_type": event_type,
        "resource_type": resource_type,
        "resource_id": resource_id,
    }


@celery_app.task(  # type: ignore[untyped-decorator]
    name="shiftpulse.notifications.dispatch_exception_alert",
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(psycopg.OperationalError, ConnectionError),
    retry_backoff=True,
    max_retries=5,
)
def dispatch_exception_alert(
    *,
    org_id: str,
    shift_id: str,
    attendance_event_id: str,
    reasons: list[str],
) -> dict[str, Any]:
    """Load committed Shift & AttendanceEvent under RLS via sync psycopg 3 for alert dispatch."""
    dsn = _resolve_sync_dsn()
    with psycopg.connect(dsn, connect_timeout=5) as conn, conn.cursor() as cur:
        cur.execute("SELECT set_config('app.org_id', %s, true)", (org_id,))
        cur.execute(
            """
            SELECT
                s.status::text,
                s.client_tenant_id::text,
                s.work_site_id::text,
                ae.worker_id::text
            FROM shifts s
            JOIN attendance_events ae ON ae.shift_id = s.id
            WHERE s.id = %s AND ae.id = %s
            """,
            (shift_id, attendance_event_id),
        )
        row = cur.fetchone()

    if row is None:
        return {
            "dispatched": False,
            "org_id": org_id,
            "shift_id": shift_id,
            "attendance_event_id": attendance_event_id,
            "reasons": reasons,
        }

    shift_status, client_tenant_id, work_site_id, worker_id = row
    return {
        "dispatched": True,
        "org_id": org_id,
        "shift_id": shift_id,
        "attendance_event_id": attendance_event_id,
        "shift_status": shift_status,
        "client_tenant_id": client_tenant_id,
        "work_site_id": work_site_id,
        "worker_id": worker_id,
        "reasons": reasons,
    }
