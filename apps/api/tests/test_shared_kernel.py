"""Tests for the shared kernel: UUIDv7, RFC 9457 Problem Details, and Unit of Work after_commit."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from shiftpulse_api.shared.db import UnitOfWork
from shiftpulse_api.shared.problems import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    register_problem_handlers,
)
from shiftpulse_api.shared.uuid7 import generate_uuid7


def test_generate_uuid7_produces_rfc9562_v7_and_monotonic_ordering() -> None:
    ids = [generate_uuid7() for _ in range(50)]

    for uid in ids:
        assert isinstance(uid, uuid.UUID)
        assert uid.version == 7
        assert uid.variant == uuid.RFC_4122

    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)


def test_problem_details_maps_domain_errors_and_validation_errors_to_rfc9457() -> None:
    app = FastAPI()
    register_problem_handlers(app)

    @app.get("/conflict")
    def raise_conflict() -> None:
        raise ConflictError(detail="Shift is already assigned.", instance="/conflict")

    @app.get("/forbidden")
    def raise_forbidden() -> None:
        raise ForbiddenError(detail="Missing permission shift:write.")

    @app.get("/unauthorized")
    def raise_unauthorized() -> None:
        raise UnauthorizedError(detail="Invalid bearer token.")

    @app.get("/not-found")
    def raise_not_found() -> None:
        raise NotFoundError(detail="Shift not found.")

    @app.get("/items/{item_id}")
    def get_item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    client = TestClient(app)

    res = client.get("/conflict")
    assert res.status_code == 409
    assert res.headers["content-type"].startswith("application/problem+json")
    body = res.json()
    assert body["type"] == "https://shiftpulse.io/problems/conflict"
    assert body["title"] == "Conflict"
    assert body["status"] == 409
    assert body["detail"] == "Shift is already assigned."
    assert body["instance"] == "/conflict"

    for path, status in [
        ("/forbidden", 403),
        ("/unauthorized", 401),
        ("/not-found", 404),
    ]:
        err_res = client.get(path)
        assert err_res.status_code == status
        assert err_res.headers["content-type"].startswith("application/problem+json")
        assert err_res.json()["status"] == status

    val_res = client.get("/items/not-an-int")
    assert val_res.status_code == 422
    assert val_res.headers["content-type"].startswith("application/problem+json")
    val_body = val_res.json()
    assert val_body["status"] == 422
    assert val_body["title"] == "Validation Error"
    assert isinstance(val_body["errors"], list)
    assert len(val_body["errors"]) >= 1


class _FakeAsyncSession:
    def __init__(self) -> None:
        self.events: list[str] = []

    async def commit(self) -> None:
        self.events.append("commit")

    async def rollback(self) -> None:
        self.events.append("rollback")


@pytest.mark.asyncio
async def test_unit_of_work_dispatches_after_commit_tasks_only_after_commit() -> None:
    session = _FakeAsyncSession()
    dispatched: list[str] = []

    uow = UnitOfWork(session=session)  # type: ignore[arg-type]
    uow.after_commit(lambda: dispatched.append("task_1"))
    uow.after_commit(lambda: dispatched.append("task_2"))

    assert dispatched == []

    await uow.commit()

    assert session.events == ["commit"]
    assert dispatched == ["task_1", "task_2"]


@pytest.mark.asyncio
async def test_unit_of_work_discards_after_commit_tasks_on_rollback() -> None:
    session = _FakeAsyncSession()
    dispatched: list[Any] = []

    uow = UnitOfWork(session=session)  # type: ignore[arg-type]
    uow.after_commit(lambda: dispatched.append("should_not_run"))

    await uow.rollback()

    assert session.events == ["rollback"]
    assert dispatched == []
