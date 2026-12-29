"""Tests for the minimal Phase 1 `ai` seam and Langfuse Cloud Free Tier no-op config."""

from __future__ import annotations

import sys

import pytest

from shiftpulse_api.config import Settings
from shiftpulse_api.slices.ai.domain import LangfuseRuntimeConfig, TraceMetadata
from shiftpulse_api.slices.ai.tracing import NoOpTracer, build_tracer


def test_ai_seam_defaults_to_noop_tracer_when_langfuse_disabled() -> None:
    settings = Settings(app_env="local", auth_mode="test_jwks", langfuse_enabled=False)

    tracer = build_tracer(settings)

    assert isinstance(tracer, NoOpTracer)
    assert tracer.enabled is False

    # Recording a span/trace in no-op mode must succeed with zero network calls
    with tracer.span("phase1.noop_check", TraceMetadata(org_id="org-1", user_id="user-1")) as span:
        span.set_attribute("status", "ok")


def test_ai_seam_validates_langfuse_cloud_credentials_when_enabled() -> None:
    incomplete = Settings(
        app_env="local",
        auth_mode="test_jwks",
        langfuse_enabled=True,
        langfuse_public_key="",
        langfuse_secret_key="",
    )
    with pytest.raises(RuntimeError, match="LANGFUSE_PUBLIC_KEY"):
        build_tracer(incomplete)

    configured = Settings(
        app_env="local",
        auth_mode="test_jwks",
        langfuse_enabled=True,
        langfuse_base_url="https://cloud.langfuse.com",
        langfuse_public_key="pk-lf-test",
        langfuse_secret_key="sk-lf-test",
        langfuse_project_name="shiftpulse-local",
    )
    tracer = build_tracer(configured)
    assert tracer.enabled is True
    assert isinstance(tracer.config, LangfuseRuntimeConfig)
    assert tracer.config.base_url == "https://cloud.langfuse.com"
    assert tracer.config.project_name == "shiftpulse-local"


def test_phase1_activates_zero_runtime_llm_dependencies() -> None:
    for forbidden_pkg in ("langchain", "langchain_core", "langgraph", "langfuse", "openai"):
        assert forbidden_pkg not in sys.modules
