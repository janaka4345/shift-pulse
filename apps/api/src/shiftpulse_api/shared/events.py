"""Post-commit operational live events over Redis Pub/Sub with Last-Event-ID replay."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.celery_app import enqueue_operational_task
from shiftpulse_api.shared.db import register_after_commit
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    ScopeGrant,
    is_work_site_in_scope,
)

logger = logging.getLogger(__name__)

OPS_HISTORY_MAX_EVENTS = 500
OPS_HISTORY_TTL_SECONDS = 3600


def ops_channel_key(org_id: uuid.UUID) -> str:
    """Canonical Redis Pub/Sub channel scoped strictly to one Organization."""
    return f"shiftpulse:ops:channel:{org_id}"


def ops_history_key(org_id: uuid.UUID) -> str:
    """Canonical Redis List storing recent serialized ops events for Last-Event-ID replay."""
    return f"shiftpulse:ops:history:{org_id}"


@dataclass(frozen=True, slots=True)
class OpsEvent:
    """Live operational event broadcast over Redis Pub/Sub and SSE."""

    event_id: str
    org_id: uuid.UUID
    event_type: str
    client_tenant_id: uuid.UUID | None
    work_site_id: uuid.UUID | None
    resource_type: str
    resource_id: uuid.UUID
    occurred_at: datetime
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.payload,
            "event_id": self.event_id,
            "org_id": str(self.org_id),
            "event_type": self.event_type,
            "client_tenant_id": (
                str(self.client_tenant_id) if self.client_tenant_id is not None else None
            ),
            "work_site_id": str(self.work_site_id) if self.work_site_id is not None else None,
            "resource_type": self.resource_type,
            "resource_id": str(self.resource_id),
            "occurred_at": self.occurred_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        }


def build_ops_event(
    *,
    org_id: uuid.UUID,
    event_type: str,
    resource_type: str,
    resource_id: uuid.UUID,
    client_tenant_id: uuid.UUID | None = None,
    work_site_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> OpsEvent:
    """Create a monotonic UUIDv7-identified OpsEvent."""
    return OpsEvent(
        event_id=str(generate_uuid7()),
        org_id=org_id,
        event_type=event_type,
        client_tenant_id=client_tenant_id,
        work_site_id=work_site_id,
        resource_type=resource_type,
        resource_id=resource_id,
        occurred_at=datetime.now(UTC),
        payload=payload or {},
    )


def format_sse_frame(event_dict: dict[str, Any]) -> str:
    """Serialize an event dictionary into a standard Server-Sent Events frame."""
    event_id = str(event_dict["event_id"])
    event_type = str(event_dict["event_type"])
    data = json.dumps(event_dict, separators=(",", ":"))
    return f"id: {event_id}\nevent: {event_type}\ndata: {data}\n\n"


def is_ops_event_in_scope(
    principal: Principal,
    grants: Iterable[ScopeGrant],
    event_dict: dict[str, Any],
) -> bool:
    """Enforce Organization isolation and Site Manager hierarchical scope on SSE events."""
    if str(event_dict.get("org_id")) != str(principal.org_id):
        return False
    if principal.role is Role.WORKER:
        return False
    if principal.role is not Role.SITE_MANAGER:
        return True

    raw_tenant = event_dict.get("client_tenant_id")
    raw_site = event_dict.get("work_site_id")
    if raw_tenant is None or raw_site is None:
        return any(g.client_tenant_id is None and g.work_site_id is None for g in grants)

    return is_work_site_in_scope(grants, uuid.UUID(str(raw_tenant)), uuid.UUID(str(raw_site)))


async def publish_ops_event(
    redis_client: aioredis.Redis | None,
    event: OpsEvent,
) -> None:
    """Persist event in the org's replay buffer and publish to Redis Pub/Sub (best-effort)."""
    if redis_client is None:
        return
    serialized = json.dumps(event.to_dict(), separators=(",", ":"))
    history_key = ops_history_key(event.org_id)
    channel_key = ops_channel_key(event.org_id)
    try:
        pipe = redis_client.pipeline()
        pipe.rpush(history_key, serialized)
        pipe.ltrim(history_key, -OPS_HISTORY_MAX_EVENTS, -1)
        pipe.expire(history_key, OPS_HISTORY_TTL_SECONDS)
        pipe.publish(channel_key, serialized)
        await pipe.execute()
    except Exception:
        logger.warning("Failed to publish live ops event to Redis Pub/Sub", exc_info=True)


def schedule_ops_event_after_commit(
    session: AsyncSession,
    *,
    redis_client: aioredis.Redis | None,
    event: OpsEvent,
    celery_task_name: str | None = None,
    celery_queue: str = "default",
    celery_kwargs: dict[str, Any] | None = None,
) -> None:
    """Register a post-commit hook publishing the live event and optional Celery task."""

    async def _dispatch() -> None:
        await publish_ops_event(redis_client, event)
        if celery_task_name is not None:
            enqueue_operational_task(
                celery_task_name,
                queue=celery_queue,
                kwargs=celery_kwargs or {},
            )

    register_after_commit(session, _dispatch)
