"""Identity slice FastAPI dependencies and endpoints."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shiftpulse_api.shared.db import (
    create_async_db_engine,
    create_session_factory,
    set_rls_org_id,
)
from shiftpulse_api.shared.problems import AppError, ForbiddenError, UnauthorizedError
from shiftpulse_api.slices.identity.domain import (
    Principal,
    Role,
    has_any_role,
    has_permission,
)
from shiftpulse_api.slices.identity.handlers import list_audit_logs
from shiftpulse_api.slices.identity.jwks import JwtVerifier

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentPrincipalResponse(BaseModel):
    """Public identity DTO returned by GET /api/v1/auth/me."""

    user_id: uuid.UUID
    org_id: uuid.UUID
    role: Role
    permissions: list[str]
    email: str | None = None


class AuditLogItem(BaseModel):
    """Append-only audit log entry DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    actor_user_id: uuid.UUID
    actor_role: str
    action: str
    resource_type: str
    resource_id: uuid.UUID | None = None
    payload: dict[str, Any]
    created_at: datetime


class AuditLogListResponse(BaseModel):
    """Paginated list of append-only audit log entries."""

    items: list[AuditLogItem]


def get_current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Principal:
    """Validate the Bearer RS256 JWT and return the authenticated Principal."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError(detail="Missing Bearer authentication token.")

    verifier: JwtVerifier = request.app.state.jwt_verifier
    return verifier.verify(credentials.credentials)


CurrentPrincipal = Annotated[Principal, Depends(get_current_principal)]


def require_permission(permission: str) -> Callable[..., Principal]:
    """FastAPI dependency enforcing a concise `resource:action` permission."""

    def _dependency(principal: CurrentPrincipal) -> Principal:
        if not has_permission(principal, permission):
            raise ForbiddenError(detail=f"Missing required permission '{permission}'.")
        return principal

    return _dependency


def require_roles(*roles: Role) -> Callable[..., Principal]:
    """FastAPI dependency enforcing membership in one of the canonical roles."""

    def _dependency(principal: CurrentPrincipal) -> Principal:
        if not has_any_role(principal, roles):
            allowed = ", ".join(r.value for r in roles)
            raise ForbiddenError(detail=f"Role '{principal.role.value}' is not in [{allowed}].")
        return principal

    return _dependency


def _get_or_create_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] | None = getattr(
        request.app.state, "session_factory", None
    )
    if factory is not None:
        return factory

    database_url: str = request.app.state.settings.database_url
    if not database_url:
        raise AppError(detail="DATABASE_URL is not configured.")

    engine = create_async_db_engine(database_url)
    factory = create_session_factory(engine)
    request.app.state.db_engine = engine
    request.app.state.session_factory = factory
    return factory


async def get_rls_session(
    request: Request,
    principal: CurrentPrincipal,
) -> AsyncIterator[AsyncSession]:
    """Open an AsyncSession bound to the authenticated Principal's Organization via RLS."""
    session_factory = _get_or_create_session_factory(request)
    async with session_factory() as session:
        async with session.begin():
            await set_rls_org_id(session, principal.org_id)
            yield session


RlsSession = Annotated[AsyncSession, Depends(get_rls_session)]

router = APIRouter(prefix="/api/v1", tags=["identity"])


@router.get("/auth/me", response_model=CurrentPrincipalResponse, operation_id="getCurrentPrincipal")
def get_me(principal: CurrentPrincipal) -> CurrentPrincipalResponse:
    """Return the authenticated principal's identity, Organization, role, and permissions."""
    return CurrentPrincipalResponse(
        user_id=principal.user_id,
        org_id=principal.org_id,
        role=principal.role,
        permissions=sorted(principal.permissions),
        email=principal.email,
    )


@router.get("/audit-logs", response_model=AuditLogListResponse, operation_id="listAuditLogs")
async def get_audit_logs(
    _principal: Annotated[Principal, Depends(require_permission("audit:read"))],
    session: RlsSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditLogListResponse:
    """List append-only audit logs for the authenticated Organization (enforced by RLS)."""
    rows = await list_audit_logs(session, limit=limit)
    return AuditLogListResponse(
        items=[
            AuditLogItem(
                id=row.id,
                org_id=row.org_id,
                actor_user_id=row.actor_user_id,
                actor_role=row.actor_role,
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                payload=row.payload,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )
