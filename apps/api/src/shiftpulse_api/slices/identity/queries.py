"""Read-only CQRS queries owned by the identity slice (including 60s Redis-cached scope grants)."""

from __future__ import annotations

import json
import logging
import uuid

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.audit import AuditLog
from shiftpulse_api.slices.identity.domain import ScopeGrant
from shiftpulse_api.slices.identity.models import UserScopeGrant

logger = logging.getLogger(__name__)

SCOPE_GRANT_CACHE_TTL_SECONDS = 60


def scope_grants_cache_key(org_id: uuid.UUID, user_id: uuid.UUID) -> str:
    """Canonical Redis cache key for a user's hierarchical scope grants."""
    return f"shiftpulse:scope_grants:{org_id}:{user_id}"


async def invalidate_scope_grants_cache(
    redis_client: aioredis.Redis | None,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Best-effort invalidation of a user's cached scope grants after a grant mutation."""
    if redis_client is None:
        return
    try:
        await redis_client.delete(scope_grants_cache_key(org_id, user_id))
    except Exception:
        logger.warning("Failed to invalidate Redis scope grant cache", exc_info=True)


async def list_audit_logs(session: AsyncSession, *, limit: int = 50) -> list[AuditLog]:
    """Return audit logs visible under the active PostgreSQL RLS org_id session."""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def list_scope_grants(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None = None,
) -> list[UserScopeGrant]:
    """List scope grants visible under the active PostgreSQL RLS org_id session."""
    stmt = select(UserScopeGrant).order_by(UserScopeGrant.created_at.desc())
    if user_id is not None:
        stmt = stmt.where(UserScopeGrant.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_user_scope_grants(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    redis_client: aioredis.Redis | None = None,
) -> tuple[ScopeGrant, ...]:
    """Resolve a Site Manager's scope grants with 60-second Redis caching.

    Falls back to PostgreSQL if Redis is unavailable (never fails open).
    """
    cache_key = scope_grants_cache_key(org_id, user_id)
    if redis_client is not None:
        try:
            cached = await redis_client.get(cache_key)
            if cached is not None:
                parsed = json.loads(cached)
                return tuple(
                    ScopeGrant(
                        client_tenant_id=(
                            uuid.UUID(item["client_tenant_id"])
                            if item["client_tenant_id"] is not None
                            else None
                        ),
                        work_site_id=(
                            uuid.UUID(item["work_site_id"])
                            if item["work_site_id"] is not None
                            else None
                        ),
                    )
                    for item in parsed
                )
        except Exception:
            logger.warning(
                "Redis scope grant read failed; falling back to PostgreSQL",
                exc_info=True,
            )

    rows = await list_scope_grants(session, user_id=user_id)
    grants = tuple(
        ScopeGrant(
            client_tenant_id=row.client_tenant_id,
            work_site_id=row.work_site_id,
        )
        for row in rows
    )

    if redis_client is not None:
        try:
            serialized = json.dumps(
                [
                    {
                        "client_tenant_id": (
                            str(g.client_tenant_id) if g.client_tenant_id is not None else None
                        ),
                        "work_site_id": (
                            str(g.work_site_id) if g.work_site_id is not None else None
                        ),
                    }
                    for g in grants
                ]
            )
            await redis_client.set(cache_key, serialized, ex=SCOPE_GRANT_CACHE_TTL_SECONDS)
        except Exception:
            logger.warning(
                "Redis scope grant write failed; continuing without cache",
                exc_info=True,
            )

    return grants
