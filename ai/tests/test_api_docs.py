"""The committed AI-service OpenAPI snapshot (docs/api) must match the code."""
import json
import os
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_openapi_snapshot_is_up_to_date():
    os.environ.setdefault("AI_SERVICE_API_KEY", "x" * 32)
    from service.app import app
    saved = json.loads((DOCS / "api" / "ai-service-openapi.json").read_text(encoding="utf-8"))
    assert saved == app.openapi(), "API changed: run  python docs/tools/build_api_docs.py"
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            assert op.get("description"), f"{method.upper()} {path} has no description"
