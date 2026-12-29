"""FastAPI authentication, RBAC, and RLS session dependencies for all slices."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.db import open_rls_session
from shiftpulse_api.shared.problems import ForbiddenError, UnauthorizedError
from shiftpulse_api.slices.identity.domain import Principal, has_permission
from shiftpulse_api.slices.identity.jwks import JwtVerifier

bearer_scheme = HTTPBearer(auto_error=False)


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


def require_any_permission(*permissions: str) -> Callable[..., Principal]:
    """FastAPI dependency enforcing that the caller holds at least one listed permission."""

    def _dependency(principal: CurrentPrincipal) -> Principal:
        if not any(has_permission(principal, perm) for perm in permissions):
            joined = ", ".join(permissions)
            raise ForbiddenError(detail=f"Missing required permission (one of: {joined}).")
        return principal

    return _dependency


async def get_rls_session(
    request: Request,
    principal: CurrentPrincipal,
) -> AsyncIterator[AsyncSession]:
    """Open an AsyncSession bound to the authenticated Principal's Organization via RLS."""
    async with open_rls_session(request, principal.org_id) as session:
        yield session


RlsSession = Annotated[AsyncSession, Depends(get_rls_session)]
