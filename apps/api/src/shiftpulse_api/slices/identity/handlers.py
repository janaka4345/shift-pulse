"""Identity slice write and query handlers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.audit import AuditLog


async def list_audit_logs(session: AsyncSession, *, limit: int = 50) -> list[AuditLog]:
    """Return audit logs visible under the active PostgreSQL RLS org_id session."""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())
