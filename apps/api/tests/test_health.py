"""Placeholder FastAPI health and readiness probe seam tests."""

from fastapi.testclient import TestClient

from shiftpulse_api.main import create_app


def test_healthz_returns_200_without_external_dependencies() -> None:
    app = create_app(check_postgres=lambda: False, check_redis=lambda: False)
    client = TestClient(app)

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_returns_200_when_postgres_and_redis_are_reachable() -> None:
    app = create_app(check_postgres=lambda: True, check_redis=lambda: True)
    client = TestClient(app)

    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "postgres": "ok",
        "redis": "ok",
    }


def test_readyz_returns_503_when_postgres_or_redis_is_unavailable() -> None:
    app = create_app(check_postgres=lambda: True, check_redis=lambda: False)
    client = TestClient(app)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "postgres": "ok",
        "redis": "error",
    }


def test_api_health_placeholder_responds_under_public_api_prefix() -> None:
    app = create_app(check_postgres=lambda: True, check_redis=lambda: True)
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "shiftpulse-api"
    assert body["status"] == "ok"
