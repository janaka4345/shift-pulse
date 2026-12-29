"""Tests for WorkOS/test_jwks RS256 JWT verification, canonical RBAC, and startup guards."""

from __future__ import annotations

import uuid
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from shiftpulse_api.config import Settings, validate_runtime_settings
from shiftpulse_api.main import create_app
from shiftpulse_api.slices.identity.api import require_permission
from shiftpulse_api.slices.identity.domain import (
    CANONICAL_ROLE_PERMISSIONS,
    Principal,
    Role,
)
from shiftpulse_api.slices.identity.jwks import mint_test_token


@pytest.mark.parametrize(
    "role",
    [
        Role.ORG_ADMIN,
        Role.OPS_DISPATCHER,
        Role.SITE_MANAGER,
        Role.PAYROLL_ADMIN,
        Role.WORKER,
    ],
)
def test_auth_me_accepts_rs256_test_jwks_tokens_for_all_canonical_roles(role: Role) -> None:
    settings = Settings(app_env="local", auth_mode="test_jwks", langfuse_enabled=False)
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)
    client = TestClient(app)

    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    token = mint_test_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        email=f"{role.value}@example.com",
    )

    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200
    body = response.json()
    assert body["user_id"] == str(user_id)
    assert body["org_id"] == str(org_id)
    assert body["role"] == role.value
    assert body["email"] == f"{role.value}@example.com"
    assert set(body["permissions"]) == set(CANONICAL_ROLE_PERMISSIONS[role])


def test_auth_me_rejects_missing_or_invalid_bearer_token_with_rfc9457_401() -> None:
    settings = Settings(app_env="local", auth_mode="test_jwks", langfuse_enabled=False)
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)
    client = TestClient(app)

    missing_res = client.get("/api/v1/auth/me")
    assert missing_res.status_code == 401
    assert missing_res.headers["content-type"].startswith("application/problem+json")

    bad_res = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-jwt"})
    assert bad_res.status_code == 401
    assert bad_res.headers["content-type"].startswith("application/problem+json")


def test_require_permission_enforces_concise_resource_action_claims() -> None:
    settings = Settings(app_env="local", auth_mode="test_jwks", langfuse_enabled=False)
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)

    @app.get("/api/v1/test-protected")
    def protected_route(
        principal: Annotated[Principal, Depends(require_permission("audit:read"))],
    ) -> dict[str, str]:
        return {"role": principal.role.value}

    client = TestClient(app)
    org_id = uuid.uuid4()

    worker_token = mint_test_token(user_id=uuid.uuid4(), org_id=org_id, role=Role.WORKER)
    denied = client.get(
        "/api/v1/test-protected", headers={"Authorization": f"Bearer {worker_token}"}
    )
    assert denied.status_code == 403
    assert denied.headers["content-type"].startswith("application/problem+json")

    admin_token = mint_test_token(user_id=uuid.uuid4(), org_id=org_id, role=Role.ORG_ADMIN)
    allowed = client.get(
        "/api/v1/test-protected", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert allowed.status_code == 200
    assert allowed.json() == {"role": "org_admin"}


@pytest.mark.parametrize("env", ["dev", "prod", "DEV", "PROD"])
def test_test_jwks_is_strictly_rejected_at_startup_in_dev_and_prod(env: str) -> None:
    settings = Settings(app_env=env, auth_mode="test_jwks", langfuse_enabled=False)

    with pytest.raises(RuntimeError, match="test_jwks"):
        validate_runtime_settings(settings)

    with pytest.raises(RuntimeError, match="test_jwks"):
        create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)


def test_workos_mode_requires_issuer_and_audience_at_startup() -> None:
    incomplete = Settings(
        app_env="dev",
        auth_mode="workos",
        workos_client_id="client_test",
        workos_issuer="",
        workos_audience="",
        langfuse_enabled=False,
    )
    with pytest.raises(RuntimeError, match="WORKOS_ISSUER"):
        validate_runtime_settings(incomplete)
