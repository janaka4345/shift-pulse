"""Langfuse Cloud Free Tier runtime seam with strict no-op mode for tests and CI.

Phase 1 activates zero LLM, LangChain, LangGraph, or Langfuse SDK runtime dependencies.
Phase 2 plugs live Langfuse CallbackHandler / @observe instrumentation into this seam.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol

from shiftpulse_api.config import Settings
from shiftpulse_api.slices.ai.domain import LangfuseRuntimeConfig, TraceMetadata


class SpanHandle(Protocol):
    """Minimal span handle interface."""

    def set_attribute(self, key: str, value: Any) -> None: ...


class _NoOpSpan:
    def set_attribute(self, key: str, value: Any) -> None:
        return None


class AiTracer(Protocol):
    """Tracer seam implemented by NoOpTracer in Phase 1 / tests and Langfuse in Phase 2."""

    enabled: bool
    config: LangfuseRuntimeConfig

    @contextmanager
    def span(self, name: str, metadata: TraceMetadata) -> Iterator[SpanHandle]: ...


class NoOpTracer:
    """Zero-dependency no-op tracer used when LANGFUSE_ENABLED=false (tests & CI)."""

    def __init__(self, config: LangfuseRuntimeConfig) -> None:
        self.enabled = False
        self.config = config

    @contextmanager
    def span(self, name: str, metadata: TraceMetadata) -> Iterator[SpanHandle]:
        yield _NoOpSpan()


class ConfiguredLangfuseSeamTracer:
    """Phase 1 Langfuse Cloud Free Tier config-validated seam (no live LLM SDK yet)."""

    def __init__(self, config: LangfuseRuntimeConfig) -> None:
        self.enabled = True
        self.config = config

    @contextmanager
    def span(self, name: str, metadata: TraceMetadata) -> Iterator[SpanHandle]:
        # Phase 2 attaches the Langfuse Cloud client here without changing callers.
        yield _NoOpSpan()


def build_tracer(settings: Settings) -> AiTracer:
    """Build the Phase 1 AI tracer from runtime settings."""
    config = LangfuseRuntimeConfig(
        enabled=settings.langfuse_enabled,
        base_url=settings.langfuse_base_url,
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        project_name=settings.langfuse_project_name,
    )
    if not config.enabled:
        return NoOpTracer(config)

    if not config.public_key or not config.secret_key:
        raise RuntimeError(
            "LANGFUSE_ENABLED=true requires LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY."
        )
    return ConfiguredLangfuseSeamTracer(config)
