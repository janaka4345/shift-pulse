"""Pure-Python AI observability seam domain types (Phase 1)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class LangfuseRuntimeConfig:
    """Validated Langfuse Cloud Free Tier runtime configuration."""

    enabled: bool
    base_url: str
    public_key: str
    secret_key: str
    project_name: str


@dataclass(frozen=True, slots=True)
class TraceMetadata:
    """Tenant-scoped trace attributes propagated to Langfuse in Phase 2."""

    org_id: str
    user_id: str | None = None
    client_tenant_id: str | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)
