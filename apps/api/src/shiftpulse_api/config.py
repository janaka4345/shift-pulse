"""Runtime settings and startup safety guards for ShiftPulse API."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

RESTRICTED_ENVIRONMENTS = frozenset({"dev", "prod", "production"})
AuthMode = Literal["test_jwks", "workos"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: str = "local"
    auth_mode: str = "test_jwks"
    allow_software_device_keys: bool = False

    # WorkOS RS256 JWT verification settings
    workos_client_id: str = ""
    workos_jwks_url: str = ""
    workos_issuer: str = ""
    workos_audience: str = ""

    # PostgreSQL 18 + pgvector (psycopg 3)
    database_url: str = ""
    database_sync_url: str = ""

    # Redis & Celery
    redis_url: str = ""
    celery_broker_url: str = ""
    celery_result_backend: str = ""

    # Langfuse Cloud Free Tier (zero local containers; no-op when disabled)
    langfuse_enabled: bool = False
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_project_name: str = "shiftpulse-local"

    @property
    def resolved_workos_jwks_url(self) -> str:
        if self.workos_jwks_url:
            return self.workos_jwks_url
        if self.workos_client_id:
            return f"https://api.workos.com/sso/jwks/{self.workos_client_id}"
        return ""


def validate_runtime_settings(settings: Settings) -> None:
    """Reject insecure test-only modes in dev/prod and incomplete WorkOS configs."""
    env = settings.app_env.strip().lower()
    auth_mode = settings.auth_mode.strip().lower()

    if auth_mode not in {"test_jwks", "workos"}:
        raise RuntimeError(
            f"Unsupported AUTH_MODE='{settings.auth_mode}'. Expected 'workos' or 'test_jwks'."
        )

    if env in RESTRICTED_ENVIRONMENTS and auth_mode == "test_jwks":
        raise RuntimeError(
            f"AUTH_MODE=test_jwks is strictly forbidden when APP_ENV='{settings.app_env}'."
        )

    if env in RESTRICTED_ENVIRONMENTS and settings.allow_software_device_keys:
        raise RuntimeError(
            "ALLOW_SOFTWARE_DEVICE_KEYS=true is strictly forbidden when "
            f"APP_ENV='{settings.app_env}'."
        )

    if auth_mode == "workos":
        if not settings.resolved_workos_jwks_url:
            raise RuntimeError(
                "AUTH_MODE=workos requires WORKOS_JWKS_URL or WORKOS_CLIENT_ID."
            )
        if not settings.workos_issuer or not settings.workos_audience:
            raise RuntimeError(
                "AUTH_MODE=workos requires WORKOS_ISSUER and WORKOS_AUDIENCE to fail closed."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
