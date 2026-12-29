"""Pure-Python identity domain model: canonical roles, concise permissions, and Principal."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    """Five canonical ShiftPulse Organization roles (ADR-0001)."""

    ORG_ADMIN = "org_admin"
    OPS_DISPATCHER = "ops_dispatcher"
    SITE_MANAGER = "site_manager"
    PAYROLL_ADMIN = "payroll_admin"
    WORKER = "worker"


# Concise `resource:action` permissions to stay well below WorkOS's 3,072-byte JWT cap.
CANONICAL_ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    Role.ORG_ADMIN: frozenset(
        {
            "org:read",
            "org:write",
            "tenant:read",
            "tenant:write",
            "site:read",
            "site:write",
            "shift:read",
            "shift:write",
            "attendance:read",
            "exception:read",
            "exception:resolve",
            "timesheet:read",
            "timesheet:approve",
            "audit:read",
        }
    ),
    Role.OPS_DISPATCHER: frozenset(
        {
            "org:read",
            "tenant:read",
            "site:read",
            "shift:read",
            "shift:write",
            "attendance:read",
            "exception:read",
            "exception:resolve",
            "timesheet:read",
        }
    ),
    Role.SITE_MANAGER: frozenset(
        {
            "org:read",
            "tenant:read",
            "site:read",
            "site:write",
            "shift:read",
            "shift:write",
            "attendance:read",
            "exception:read",
            "exception:resolve",
            "timesheet:read",
            "timesheet:approve",
        }
    ),
    Role.PAYROLL_ADMIN: frozenset(
        {
            "org:read",
            "tenant:read",
            "site:read",
            "shift:read",
            "attendance:read",
            "timesheet:read",
            "timesheet:approve",
            "audit:read",
        }
    ),
    Role.WORKER: frozenset(
        {
            "org:read",
            "shift:read",
            "shift:claim",
            "attendance:read",
            "attendance:write",
            "timesheet:read",
        }
    ),
}


@dataclass(frozen=True, slots=True)
class Principal:
    """Authenticated ShiftPulse actor verified from an RS256 JWT."""

    user_id: uuid.UUID
    org_id: uuid.UUID
    role: Role
    permissions: frozenset[str]
    email: str | None = None
    workos_user_id: str | None = None


def has_permission(principal: Principal, permission: str) -> bool:
    """Return True if the principal holds the concise `resource:action` permission."""
    return permission in principal.permissions


def has_any_role(principal: Principal, roles: tuple[Role, ...]) -> bool:
    """Return True if the principal's canonical role is in `roles`."""
    return principal.role in roles
