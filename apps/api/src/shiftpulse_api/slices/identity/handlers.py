"""Write handlers owned by the identity slice (UserScopeGrant management)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from shiftpulse_api.shared.audit import record_audit_log
from shiftpulse_api.shared.problems import (
    ConflictError,
    NotFoundError,
    UnprocessableEntityError,
)
from shiftpulse_api.shared.uuid7 import generate_uuid7
from shiftpulse_api.slices.identity.domain import Principal, validate_scope_grant_hierarchy
from shiftpulse_api.slices.identity.models import User, UserScopeGrant
from shiftpulse_api.slices.tenancy.models import ClientTenant, WorkSite


async def create_scope_grant(
    session: AsyncSession,
    *,
    actor: Principal,
    user_id: uuid.UUID,
    client_tenant_id: uuid.UUID | None,
    work_site_id: uuid.UUID | None,
) -> UserScopeGrant:
    """Create a hierarchical scope grant for a user within the actor's Organization."""
    try:
        validate_scope_grant_hierarchy(
            client_tenant_id=client_tenant_id,
            work_site_id=work_site_id,
        )
    except ValueError as exc:
        raise UnprocessableEntityError(detail=str(exc)) from exc

    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise NotFoundError(detail=f"User '{user_id}' not found in this Organization.")

    if client_tenant_id is not None:
        tenant = await session.scalar(
            select(ClientTenant).where(ClientTenant.id == client_tenant_id)
        )
        if tenant is None:
            raise NotFoundError(
                detail=f"Client Tenant '{client_tenant_id}' not found in this Organization."
            )

    if work_site_id is not None:
        site = await session.scalar(select(WorkSite).where(WorkSite.id == work_site_id))
        if site is None:
            raise NotFoundError(
                detail=f"Work Site '{work_site_id}' not found in this Organization."
            )
        if site.client_tenant_id != client_tenant_id:
            raise UnprocessableEntityError(
                detail="Work Site does not belong to the specified Client Tenant."
            )

    grant = UserScopeGrant(
        id=generate_uuid7(),
        org_id=actor.org_id,
        user_id=user_id,
        client_tenant_id=client_tenant_id,
        work_site_id=work_site_id,
    )
    session.add(grant)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError(
            detail="An identical scope grant already exists for this user."
        ) from exc

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="scope_grant.created",
        resource_type="user_scope_grant",
        resource_id=grant.id,
        payload={
            "user_id": str(user_id),
            "client_tenant_id": str(client_tenant_id) if client_tenant_id else "ALL",
            "work_site_id": str(work_site_id) if work_site_id else "ALL",
        },
    )
    return grant


async def delete_scope_grant(
    session: AsyncSession,
    *,
    actor: Principal,
    grant_id: uuid.UUID,
) -> uuid.UUID:
    """Delete a scope grant within the actor's Organization and return its target user_id."""
    grant = await session.scalar(select(UserScopeGrant).where(UserScopeGrant.id == grant_id))
    if grant is None:
        raise NotFoundError(detail=f"Scope grant '{grant_id}' not found.")

    target_user_id = grant.user_id
    await session.delete(grant)
    await session.flush()

    await record_audit_log(
        session,
        org_id=actor.org_id,
        actor_user_id=actor.user_id,
        actor_role=actor.role.value,
        action="scope_grant.deleted",
        resource_type="user_scope_grant",
        resource_id=grant_id,
        payload={"user_id": str(target_user_id)},
    )
    return target_user_id
