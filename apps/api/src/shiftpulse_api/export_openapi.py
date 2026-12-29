"""Export the canonical ShiftPulse FastAPI OpenAPI schema to JSON."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from shiftpulse_api.config import Settings
from shiftpulse_api.main import create_app


def export_openapi_schema(output_path: Path) -> None:
    """Write a deterministic, formatted OpenAPI JSON document."""
    settings = Settings(app_env="local", auth_mode="test_jwks", langfuse_enabled=False)
    app = create_app(settings=settings, check_postgres=lambda: True, check_redis=lambda: True)
    schema = app.openapi()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    output_path.write_text(serialized, encoding="utf-8", newline="\n")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m shiftpulse_api.export_openapi <output_path>")
    export_openapi_schema(Path(sys.argv[1]).resolve())


if __name__ == "__main__":
    main()
