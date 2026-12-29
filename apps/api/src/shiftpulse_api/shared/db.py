"""SQLAlchemy 2.x Async database helpers, RLS session scoping, and Unit of Work."""

from __future__ import annotations

import inspect
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from shiftpulse_api.shared.problems import AppError


class Base(DeclarativeBase):
    """Declarative base for ShiftPulse operational ORM models."""


def normalize_async_database_url(database_url: str) -> str:
    """Ensure SQLAlchemy uses the psycopg 3 async dialect."""
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def create_async_db_engine(database_url: str, *, echo: bool = False) -> AsyncEngine:
    """Create a SQLAlchemy AsyncEngine over psycopg 3."""
    return create_async_engine(
        normalize_async_database_url(database_url),
        echo=echo,
        pool_pre_ping=True,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an AsyncSession factory with expire_on_commit disabled."""
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def set_rls_org_id(session: AsyncSession, org_id: uuid.UUID) -> None:
    """Bind PostgreSQL transaction-local `app.org_id` for Row-Level Security.

    Uses `set_config('app.org_id', :org_id, true)` which is transaction-local
    (identical to `SET LOCAL app.org_id`) and safely parameterized.
    """
    await session.execute(
        text("SELECT set_config('app.org_id', :org_id, true)"),
        {"org_id": str(org_id)},
    )


def get_or_create_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Return the app's AsyncSession factory, creating the engine once if configured."""
    factory: async_sessionmaker[AsyncSession] | None = getattr(
        request.app.state, "session_factory", None
    )
    if factory is not None:
        return factory

    database_url: str = request.app.state.settings.database_url
    if not database_url:
        raise AppError(detail="DATABASE_URL is not configured.")

    engine = create_async_db_engine(database_url)
    factory = create_session_factory(engine)
    request.app.state.db_engine = engine
    request.app.state.session_factory = factory
    return factory


def register_after_commit(session: AsyncSession, callback: PostCommitCallback) -> None:
    """Register a sync or async callback to execute only after the RLS transaction commits."""
    callbacks: list[PostCommitCallback] = session.info.setdefault("after_commit", [])
    callbacks.append(callback)


@asynccontextmanager
async def open_rls_session(request: Request, org_id: uuid.UUID) -> AsyncIterator[AsyncSession]:
    """Open a transaction-scoped AsyncSession with `app.org_id` set for RLS."""
    session_factory = get_or_create_session_factory(request)
    async with session_factory() as session:
        async with session.begin():
            await set_rls_org_id(session, org_id)
            yield session
        callbacks: list[PostCommitCallback] = session.info.pop("after_commit", [])
        for callback in callbacks:
            result = callback()
            if inspect.isawaitable(result):
                await result


PostCommitCallback = Callable[[], Any]


class UnitOfWork:
    """Transaction boundary with `after_commit` background task dispatch."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self._after_commit_callbacks: list[PostCommitCallback] = []

    def after_commit(self, callback: PostCommitCallback) -> None:
        """Schedule a callable (e.g. Celery `.delay()`) to run only after commit succeeds."""
        self._after_commit_callbacks.append(callback)

    async def commit(self) -> None:
        """Commit the active transaction, then flush all registered after-commit callbacks."""
        await self.session.commit()
        callbacks = list(self._after_commit_callbacks)
        self._after_commit_callbacks.clear()
        for callback in callbacks:
            callback()

    async def rollback(self) -> None:
        """Rollback the active transaction and discard any queued after-commit callbacks."""
        self._after_commit_callbacks.clear()
        await self.session.rollback()
