"""Minimal runtime settings for the Issue 02 foundation stack."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: str = "local"
    auth_mode: str = "test_jwks"
    database_url: str = ""
    database_sync_url: str = ""
    redis_url: str = ""
    celery_broker_url: str = ""
    celery_result_backend: str = ""
    langfuse_enabled: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
