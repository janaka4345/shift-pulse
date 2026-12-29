"""ShiftPulse FastAPI placeholder application with internal probes."""

from collections.abc import Callable

import psycopg
import redis
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from shiftpulse_api.config import get_settings

DependencyCheck = Callable[[], bool]


def _default_check_postgres() -> bool:
    settings = get_settings()
    dsn = settings.database_sync_url or settings.database_url
    if not dsn:
        return False
    normalized = dsn.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with psycopg.connect(normalized, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return cur.fetchone() is not None
    except Exception:
        return False


def _default_check_redis() -> bool:
    settings = get_settings()
    if not settings.redis_url:
        return False
    try:
        client = redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
        try:
            return bool(client.ping())
        finally:
            client.close()
    except Exception:
        return False


def create_app(
    check_postgres: DependencyCheck | None = None,
    check_redis: DependencyCheck | None = None,
) -> FastAPI:
    pg_check = check_postgres or _default_check_postgres
    redis_check = check_redis or _default_check_redis

    app = FastAPI(title="ShiftPulse API", version="0.1.0")

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz() -> JSONResponse:
        pg_ok = pg_check()
        redis_ok = redis_check()
        all_ok = pg_ok and redis_ok
        payload = {
            "status": "ready" if all_ok else "not_ready",
            "postgres": "ok" if pg_ok else "error",
            "redis": "ok" if redis_ok else "error",
        }
        return JSONResponse(status_code=200 if all_ok else 503, content=payload)

    @app.get("/api/health")
    def api_health() -> dict[str, str]:
        settings = get_settings()
        return {
            "service": "shiftpulse-api",
            "status": "ok",
            "env": settings.app_env,
        }

    return app


app = create_app()
