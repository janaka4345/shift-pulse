"""Identity slice FastAPI dependencies and endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel

from shiftpulse_api.shared.db import register_after_commit
from shiftpulse_api.shared.problems import ProblemDetail
from shiftpulse_api.shared.redis import get_or_create_redis_client
from shiftpulse_api.slices.identity.deps import (
    CurrentPrincipal,
    RlsSession,
    bearer_scheme,
    get_current_principal,
    get_rls_session,
    require_permission,
)
from shiftpulse_api.slices.identity.domain import Principal, Role
from shiftpulse_api.slices.identity.handlers import create_scope_grant, delete_scope_grant
from shiftpulse_api.slices.identity.queries import (
    invalidate_scope_grants_cache,
    list_audit_logs,
    list_scope_grants,
)

__all__ = [
    "CurrentPrincipal",
    "RlsSession",
    "bearer_scheme",
    "get_current_principal",
    "get_rls_session",
    "require_permission",
    "router",
]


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
    actor_role: Role
    action: str
    resource_type: str
    resource_id: uuid.UUID | None = None
    payload: dict[str, str]
    created_at: datetime


class AuditLogListResponse(BaseModel):
    """Paginated list of append-only audit log entries."""

    items: list[AuditLogItem]


class ScopeGrantCreateRequest(BaseModel):
    """Request payload to assign a hierarchical scope grant to a Site Manager."""

    user_id: uuid.UUID
    client_tenant_id: uuid.UUID | None = None
    work_site_id: uuid.UUID | None = None


class ScopeGrantResponse(BaseModel):
    """Hierarchical Client Tenant / Work Site scope grant DTO."""

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    client_tenant_id: uuid.UUID | None = None
    work_site_id: uuid.UUID | None = None
    created_at: datetime


class ScopeGrantListResponse(BaseModel):
    """List of hierarchical scope grants."""

    items: list[ScopeGrantResponse]


router = APIRouter(
    prefix="/api/v1",
    tags=["identity"],
    responses={
        401: {"model": ProblemDetail, "description": "Unauthorized"},
        403: {"model": ProblemDetail, "description": "Forbidden"},
        422: {"model": ProblemDetail, "description": "Validation Error"},
    },
)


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
                actor_role=Role(row.actor_role),
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                payload={str(k): str(v) for k, v in row.payload.items()},
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.post(
    "/scope-grants",
    response_model=ScopeGrantResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createScopeGrant",
    responses={
        404: {"model": ProblemDetail, "description": "Not Found"},
        409: {"model": ProblemDetail, "description": "Conflict"},
    },
)
async def post_scope_grant(
    request: Request,
    body: ScopeGrantCreateRequest,
    principal: Annotated[Principal, Depends(require_permission("org:write"))],
    session: RlsSession,
) -> ScopeGrantResponse:
    """Assign a hierarchical Client Tenant / Work Site scope grant to a user."""
    grant = await create_scope_grant(
        session,
        actor=principal,
        user_id=body.user_id,
        client_tenant_id=body.client_tenant_id,
        work_site_id=body.work_site_id,
    )
    redis_client = get_or_create_redis_client(request)
    register_after_commit(
        session,
        lambda: invalidate_scope_grants_cache(
            redis_client,
            org_id=principal.org_id,
            user_id=grant.user_id,
        ),
    )
    return ScopeGrantResponse(
        id=grant.id,
        org_id=grant.org_id,
        user_id=grant.user_id,
        client_tenant_id=grant.client_tenant_id,
        work_site_id=grant.work_site_id,
        created_at=grant.created_at,
    )


@router.get(
    "/scope-grants",
    response_model=ScopeGrantListResponse,
    operation_id="listScopeGrants",
)
async def get_scope_grants(
    _principal: Annotated[Principal, Depends(require_permission("org:write"))],
    session: RlsSession,
    user_id: uuid.UUID | None = None,
) -> ScopeGrantListResponse:
    """List hierarchical scope grants within the authenticated Organization."""
    rows = await list_scope_grants(session, user_id=user_id)
    return ScopeGrantListResponse(
        items=[
            ScopeGrantResponse(
                id=row.id,
                org_id=row.org_id,
                user_id=row.user_id,
                client_tenant_id=row.client_tenant_id,
                work_site_id=row.work_site_id,
                created_at=row.created_at,
            )
            for row in rows
        ]
    )


@router.delete(
    "/scope-grants/{grant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteScopeGrant",
    responses={404: {"model": ProblemDetail, "description": "Not Found"}},
)
async def remove_scope_grant(
    request: Request,
    grant_id: uuid.UUID,
    principal: Annotated[Principal, Depends(require_permission("org:write"))],
    session: RlsSession,
) -> Response:
    """Revoke a hierarchical scope grant and invalidate the user's Redis scope cache."""
    target_user_id = await delete_scope_grant(session, actor=principal, grant_id=grant_id)
    redis_client = get_or_create_redis_client(request)
    register_after_commit(
        session,
        lambda: invalidate_scope_grants_cache(
            redis_client,
            org_id=principal.org_id,
            user_id=target_user_id,
        ),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
