"""ShiftPulse FastAPI modular monolith entrypoint."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import psycopg
import redis
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from shiftpulse_api.config import Settings, get_settings, validate_runtime_settings
from shiftpulse_api.shared.problems import register_problem_handlers
from shiftpulse_api.slices.ai.tracing import build_tracer
from shiftpulse_api.slices.attendance.api import router as attendance_router
from shiftpulse_api.slices.identity.api import router as identity_router
from shiftpulse_api.slices.identity.jwks import JwtVerifier
from shiftpulse_api.slices.shifts.api import router as shifts_router
from shiftpulse_api.slices.shifts.ops_stream import router as ops_stream_router
from shiftpulse_api.slices.tenancy.api import router as tenancy_router
from shiftpulse_api.slices.timesheets.api import router as timesheets_router

DependencyCheck = Callable[[], bool]


class HealthResponse(BaseModel):
    """Public API health check response."""

    service: str
    status: str
    env: str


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
    *,
    settings: Settings | None = None,
    check_postgres: DependencyCheck | None = None,
    check_redis: DependencyCheck | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    validate_runtime_settings(resolved_settings)

    pg_check = check_postgres or _default_check_postgres
    redis_check = check_redis or _default_check_redis

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            engine = getattr(application.state, "db_engine", None)
            if engine is not None:
                await engine.dispose()
            redis_client = getattr(application.state, "redis_client", None)
            if redis_client is not None:
                await redis_client.aclose()

    app = FastAPI(title="ShiftPulse API", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved_settings
    app.state.jwt_verifier = JwtVerifier(resolved_settings)
    app.state.ai_tracer = build_tracer(resolved_settings)

    register_problem_handlers(app)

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

    @app.get("/api/health", response_model=HealthResponse, operation_id="getApiHealth")
    def api_health() -> HealthResponse:
        return HealthResponse(
            service="shiftpulse-api",
            status="ok",
            env=resolved_settings.app_env,
        )

    app.include_router(identity_router)
    app.include_router(tenancy_router)
    app.include_router(shifts_router)
    app.include_router(ops_stream_router)
    app.include_router(attendance_router)
    app.include_router(timesheets_router)

    return app


app = create_app()
