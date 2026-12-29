"""RS256 JWT verification via PyJWKClient and deterministic local test_jwks issuer."""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWKClient
from jwt.algorithms import RSAAlgorithm

from shiftpulse_api.config import Settings
from shiftpulse_api.shared.problems import UnauthorizedError
from shiftpulse_api.slices.identity.domain import (
    CANONICAL_ROLE_PERMISSIONS,
    Principal,
    Role,
)

TEST_JWKS_KID = "shiftpulse-test-rs256-v1"
TEST_JWKS_ISSUER = "https://test-jwks.shiftpulse.local"
TEST_JWKS_AUDIENCE = "shiftpulse-api"


def _default_test_jwks_key_path() -> Path:
    return Path(tempfile.gettempdir()) / "shiftpulse-test-jwks.pem"


def _load_or_create_test_private_key() -> rsa.RSAPrivateKey:
    """Load a shared local test RSA keypair so CLI minting matches the running API.

    Priority:
    1. ``TEST_JWKS_PRIVATE_KEY_PEM`` env var if explicitly provided.
    2. Shared temp file (``/tmp/shiftpulse-test-jwks.pem``) so ``docker compose exec api``
       signs tokens with the same ephemeral key held by the running ``uvicorn`` process.
    """
    env_pem = os.environ.get("TEST_JWKS_PRIVATE_KEY_PEM", "").strip()
    if env_pem:
        loaded = serialization.load_pem_private_key(env_pem.encode("utf-8"), password=None)
        if not isinstance(loaded, rsa.RSAPrivateKey):
            raise RuntimeError("TEST_JWKS_PRIVATE_KEY_PEM must be an RSA private key.")
        return loaded

    key_path = _default_test_jwks_key_path()
    try:
        pem_bytes = key_path.read_bytes()
        loaded = serialization.load_pem_private_key(pem_bytes, password=None)
        if isinstance(loaded, rsa.RSAPrivateKey):
            return loaded
    except FileNotFoundError:
        pass

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    try:
        fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, pem_bytes)
        finally:
            os.close(fd)
        return private_key
    except FileExistsError:
        # Another local process won the race; load its key so all processes agree.
        loaded = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if not isinstance(loaded, rsa.RSAPrivateKey):
            raise RuntimeError(
                "Shared local test JWKS key file is not an RSA private key."
            ) from None
        return loaded


@lru_cache(maxsize=1)
def _get_test_rsa_keypair() -> tuple[rsa.RSAPrivateKey, dict[str, Any]]:
    """Load or generate a shared local RS256 keypair and JWKS document for test_jwks mode."""
    private_key = _load_or_create_test_private_key()
    public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk["kid"] = TEST_JWKS_KID
    public_jwk["alg"] = "RS256"
    public_jwk["use"] = "sig"
    jwks_doc = {"keys": [public_jwk]}
    return private_key, jwks_doc


def get_test_jwks_document() -> dict[str, Any]:
    """Return the local test JWKS document."""
    _, jwks_doc = _get_test_rsa_keypair()
    return jwks_doc


def mint_test_token(
    *,
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    role: Role,
    permissions: list[str] | frozenset[str] | None = None,
    email: str | None = None,
    workos_user_id: str | None = None,
    expires_in_seconds: int = 3600,
) -> str:
    """Mint a deterministic RS256 JWT verifiable by PyJWKClient in AUTH_MODE=test_jwks."""
    private_key, _ = _get_test_rsa_keypair()
    now = datetime.now(UTC)
    resolved_permissions = (
        sorted(permissions)
        if permissions is not None
        else sorted(CANONICAL_ROLE_PERMISSIONS[role])
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org_id": str(org_id),
        "role": role.value,
        "permissions": resolved_permissions,
        "iss": TEST_JWKS_ISSUER,
        "aud": TEST_JWKS_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in_seconds)).timestamp()),
    }
    if email is not None:
        payload["email"] = email
    if workos_user_id is not None:
        payload["workos_user_id"] = workos_user_id

    return jwt.encode(
        payload,
        private_key,
        algorithm="RS256",
        headers={"kid": TEST_JWKS_KID},
    )


class _LocalTestJWKClient(PyJWKClient):
    """PyJWKClient backed by the in-process local test JWKS document."""

    def __init__(self) -> None:
        super().__init__(uri="https://test-jwks.shiftpulse.local/.well-known/jwks.json")

    def fetch_data(self) -> Any:
        return get_test_jwks_document()


def _parse_uuid_claim(claims: dict[str, Any], primary_key: str, fallback_key: str) -> uuid.UUID:
    raw = claims.get(primary_key) or claims.get(fallback_key)
    if raw is None:
        raise ValueError(f"Missing UUID claim '{primary_key}'")
    return uuid.UUID(str(raw))


class JwtVerifier:
    """Validates RS256 bearer tokens using PyJWKClient (WorkOS or local test_jwks)."""

    def __init__(self, settings: Settings) -> None:
        self._auth_mode = settings.auth_mode.strip().lower()
        if self._auth_mode == "test_jwks":
            self._jwk_client: PyJWKClient = _LocalTestJWKClient()
            self._issuer = TEST_JWKS_ISSUER
            self._audience = TEST_JWKS_AUDIENCE
        else:
            jwks_url = settings.resolved_workos_jwks_url
            if not jwks_url or not settings.workos_issuer or not settings.workos_audience:
                raise RuntimeError(
                    "AUTH_MODE=workos requires WORKOS_JWKS_URL (or WORKOS_CLIENT_ID), "
                    "WORKOS_ISSUER, and WORKOS_AUDIENCE."
                )
            self._jwk_client = PyJWKClient(jwks_url, cache_keys=True)
            self._issuer = settings.workos_issuer
            self._audience = settings.workos_audience

    def verify(self, token: str) -> Principal:
        """Verify an RS256 JWT and extract the canonical ShiftPulse Principal."""
        try:
            signing_key = self._jwk_client.get_signing_key_from_jwt(token)
            claims: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                options={"verify_aud": True, "verify_iss": True},
            )
        except jwt.PyJWTError as exc:
            raise UnauthorizedError(detail=f"Invalid or expired bearer token: {exc}") from exc

        try:
            # Support both ShiftPulse UUID `sub`/`org_id` claims (test_jwks) and
            # WorkOS custom UUID claims (`app_user_id`/`app_org_id`) alongside opaque `user_`/`org_`
            user_id = _parse_uuid_claim(claims, "app_user_id", "sub")
            org_id = _parse_uuid_claim(claims, "app_org_id", "org_id")
            role = Role(str(claims["role"]))
        except (KeyError, ValueError) as exc:
            raise UnauthorizedError(
                detail="Bearer token is missing required identity claims."
            ) from exc

        # Fail closed if permissions claim is absent or malformed
        raw_permissions = claims.get("permissions")
        if not isinstance(raw_permissions, list) or not all(
            isinstance(p, str) for p in raw_permissions
        ):
            raise UnauthorizedError(
                detail="Bearer token is missing a valid 'permissions' claim."
            )
        permissions = frozenset(raw_permissions)

        email = claims.get("email")
        workos_user_id = claims.get("workos_user_id")
        if workos_user_id is None and str(claims.get("sub", "")).startswith("user_"):
            workos_user_id = str(claims["sub"])

        return Principal(
            user_id=user_id,
            org_id=org_id,
            role=role,
            permissions=permissions,
            email=str(email) if email is not None else None,
            workos_user_id=str(workos_user_id) if workos_user_id is not None else None,
        )
