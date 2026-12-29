"""Async Redis client helper for short-TTL caching (e.g., 60s scope grants)."""

from __future__ import annotations

import redis.asyncio as aioredis
from fastapi import Request


def get_or_create_redis_client(request: Request) -> aioredis.Redis | None:
    """Return the app's async Redis client if REDIS_URL is configured, else None."""
    existing: aioredis.Redis | None = getattr(request.app.state, "redis_client", None)
    if existing is not None:
        return existing

    redis_url: str = request.app.state.settings.redis_url
    if not redis_url:
        return None

    client: aioredis.Redis = aioredis.from_url(
        redis_url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    request.app.state.redis_client = client
    return client
