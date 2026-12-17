"""The committed API reference (docs/api, docs/API_REFERENCE.md) must match the code."""
import json
from pathlib import Path

from app.main import app

DOCS = Path(__file__).resolve().parents[2] / "docs"


def test_openapi_snapshot_is_up_to_date():
    saved = json.loads((DOCS / "api" / "backend-openapi.json").read_text(encoding="utf-8"))
    assert saved == app.openapi(), "API changed: run  python docs/tools/build_api_docs.py"


def test_every_endpoint_is_described_and_in_the_reference():
    ref = (DOCS / "API_REFERENCE.md").read_text(encoding="utf-8")
    for path, ops in app.openapi()["paths"].items():
        for method, op in ops.items():
            assert op.get("description"), f"{method.upper()} {path} has no description"
            assert f"#### {method.upper()} {path}\n" in ref
