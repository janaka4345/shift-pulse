"""Live Operations Server-Sent Events (SSE) stream with tenant/scope filtering & Last-Event-ID."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Iterable
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse

from shiftpulse_api.shared.db import open_rls_session
from shiftpulse_api.shared.events import (
    format_sse_frame,
    ops_channel_key,
    ops_history_key,
)
from shiftpulse_api.shared.problems import AppError, ForbiddenError, ProblemDetail
from shiftpulse_api.shared.redis import get_or_create_redis_client
from shiftpulse_api.slices.identity.deps import require_permission
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    ScopeGrant,
    is_work_site_in_scope,
)
from shiftpulse_api.slices.identity.queries import (
    SCOPE_GRANT_CACHE_TTL_SECONDS,
    get_user_scope_grants,
)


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


router = APIRouter(
    prefix="/api/v1",
    tags=["ops"],
    responses={
        401: {"model": ProblemDetail, "description": "Unauthorized"},
        403: {"model": ProblemDetail, "description": "Forbidden"},
    },
)


@router.get(
    "/ops/stream",
    operation_id="streamOpsEvents",
    response_class=StreamingResponse,
)
async def stream_ops_events(
    request: Request,
    principal: Annotated[Principal, Depends(require_permission("shift:read"))],
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    last_event_id_query: Annotated[str | None, Query(alias="last_event_id")] = None,
    max_events: Annotated[int | None, Query(ge=1, le=500, include_in_schema=False)] = None,
    idle_timeout_seconds: Annotated[
        float | None, Query(gt=0.0, le=300.0, include_in_schema=False)
    ] = None,
) -> StreamingResponse:
    """Stream tenant- and scope-filtered live operational events over Server-Sent Events."""
    if principal.role is Role.WORKER:
        raise ForbiddenError(detail="Workers cannot subscribe to the Command Center ops stream.")

    redis_client = get_or_create_redis_client(request)
    if redis_client is None:
        raise AppError(detail="REDIS_URL must be configured for the live ops SSE stream.")

    async def _load_grants() -> tuple[ScopeGrant, ...]:
        if principal.role is not Role.SITE_MANAGER:
            return ()
        async with open_rls_session(request, principal.org_id) as session:
            return await get_user_scope_grants(
                session,
                org_id=principal.org_id,
                user_id=principal.user_id,
                redis_client=redis_client,
            )

    grants = await _load_grants()
    grants_loaded_at = time.monotonic()
    cursor = last_event_id or last_event_id_query

    async def _event_generator() -> AsyncIterator[str]:
        nonlocal grants, grants_loaded_at
        pubsub = redis_client.pubsub()
        channel = ops_channel_key(principal.org_id)
        history = ops_history_key(principal.org_id)
        seen_ids: set[str] = set()
        emitted = 0

        await pubsub.subscribe(channel)
        try:
            # 1. Replay missed events strictly after Last-Event-ID
            if cursor:
                raw_history = await cast(
                    Awaitable[list[Any]], redis_client.lrange(history, 0, -1)
                )
                for raw in raw_history:
                    ev = json.loads(raw)
                    ev_id = str(ev.get("event_id", ""))
                    if not ev_id or ev_id <= cursor:
                        continue
                    if not is_ops_event_in_scope(principal, grants, ev):
                        continue
                    seen_ids.add(ev_id)
                    yield format_sse_frame(ev)
                    emitted += 1
                    if max_events is not None and emitted >= max_events:
                        return

            # 2. Stream live Redis Pub/Sub messages
            started = time.monotonic()
            last_keepalive = started
            while True:
                if await request.is_disconnected():
                    return
                now_mono = time.monotonic()
                if idle_timeout_seconds is not None and (
                    now_mono - started >= idle_timeout_seconds
                ):
                    return
                if (
                    principal.role is Role.SITE_MANAGER
                    and now_mono - grants_loaded_at >= SCOPE_GRANT_CACHE_TTL_SECONDS
                ):
                    grants = await _load_grants()
                    grants_loaded_at = now_mono

                message = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=0.25
                )
                if message is not None and message.get("type") == "message":
                    raw_data = message.get("data")
                    if isinstance(raw_data, bytes):
                        raw_data = raw_data.decode("utf-8")
                    if isinstance(raw_data, str):
                        ev = json.loads(raw_data)
                        ev_id = str(ev.get("event_id", ""))
                        if ev_id and ev_id not in seen_ids:
                            if is_ops_event_in_scope(principal, grants, ev):
                                seen_ids.add(ev_id)
                                yield format_sse_frame(ev)
                                emitted += 1
                                if max_events is not None and emitted >= max_events:
                                    return
                else:
                    if now_mono - last_keepalive >= 15.0:
                        last_keepalive = now_mono
                        yield ": keepalive\n\n"
                    await asyncio.sleep(0.05)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()  # type: ignore[no-untyped-call]

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
