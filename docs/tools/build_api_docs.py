"""Generate the REST API reference from the code itself (never typed by hand).

    python docs/tools/build_api_docs.py          (from the smart-parking-ai folder)

1. Imports each application with its own virtual environment and dumps its
   OpenAPI schema: backend/.venv -> docs/api/backend-openapi.json,
   ai/.venv -> docs/api/ai-service-openapi.json. For the backend, the access
   level of every endpoint (public / any signed-in user / ADMIN) is read from
   its FastAPI dependencies (get_current_user, require_admin).
2. Renders both into docs/API_REFERENCE.md: every endpoint with its access,
   description, parameters, request body, responses, and every data schema.

No server, database or secret is needed: the apps are only imported. Re-run it
after changing an endpoint; the tests check that the reference is up to date.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "docs" / "api"
REFERENCE = ROOT / "docs" / "API_REFERENCE.md"

BACKEND_DUMP = r"""
import json, sys
from app.main import app
from app.core.deps import get_current_user, require_admin
from fastapi.routing import APIRoute

def calls(dep):
    for d in dep.dependencies:
        yield d.call
        yield from calls(d)

access = {}
for r in app.routes:
    if isinstance(r, APIRoute):
        cs = set(calls(r.dependant))
        level = "ADMIN" if require_admin in cs else "signed in" if get_current_user in cs else "public"
        for m in r.methods:
            access[f"{m} {r.path}"] = level
sys.stdout.write(json.dumps({"openapi": app.openapi(), "access": access}))
"""

AI_DUMP = r"""
import json, os, sys
os.environ.setdefault("AI_SERVICE_API_KEY", "x" * 32)  # importing only: the real key is never read
from service.app import app
from service.app import require_key
from fastapi.routing import APIRoute
access = {}
for r in app.routes:
    if isinstance(r, APIRoute):
        keyed = any(d.call is require_key for d in r.dependant.dependencies)
        for m in r.methods:
            access[f"{m} {r.path}"] = "X-API-Key" if keyed else "public"
sys.stdout.write(json.dumps({"openapi": app.openapi(), "access": access}))
"""


def dump(app_dir: Path, code: str) -> dict:
    py = app_dir / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    out = subprocess.run([str(py), "-c", code], cwd=app_dir, capture_output=True, env=env, check=True)
    return json.loads(out.stdout.decode("utf-8"))


# ---- rendering ---------------------------------------------------------------------
def ref_name(ref: str) -> str:
    return ref.rsplit("/", 1)[-1]


def type_of(s: dict) -> str:
    if not s:
        return "any"
    if "$ref" in s:
        return f"[{ref_name(s['$ref'])}](#schema-{ref_name(s['$ref']).lower()})"
    for key in ("anyOf", "oneOf"):
        if key in s:
            parts = [p for p in s[key] if p.get("type") != "null"]
            t = " \\| ".join(type_of(p) for p in parts)
            return t + (" \\| null" if len(parts) < len(s[key]) else "")
    if "allOf" in s and len(s["allOf"]) == 1:
        return type_of(s["allOf"][0])
    if "enum" in s:
        return " \\| ".join(f"`{v}`" for v in s["enum"])
    t = s.get("type", "any")
    if t == "array":
        return f"array of {type_of(s.get('items', {}))}"
    if s.get("format") in ("date-time", "date", "email", "binary", "uri", "time"):
        return f"{t} ({s['format']})"
    return t


def constraints(s: dict) -> str:
    s = s.get("anyOf", [s])[0] if "anyOf" in s and len([p for p in s["anyOf"] if p.get("type") != "null"]) == 1 else s
    c = []
    for k, label in (("minLength", "min length"), ("maxLength", "max length"), ("minimum", "≥"),
                     ("exclusiveMinimum", ">"), ("maximum", "≤"), ("exclusiveMaximum", "<"),
                     ("minItems", "min items"), ("maxItems", "max items"), ("pattern", "pattern")):
        if k in s:
            c.append(f"{label} `{s[k]}`" if k == "pattern" else f"{label} {s[k]}")
    return ", ".join(c)


def cell(text) -> str:
    return str(text or "").replace("\n", " ").replace("|", "\\|")


def fields_table(schema: dict, schemas: dict) -> list[str]:
    if "$ref" in schema:
        schema = schemas[ref_name(schema["$ref"])]
    props = schema.get("properties", {})
    if not props:
        return []
    req = set(schema.get("required", []))
    rows = ["| Field | Type | Required | Notes |", "|---|---|:-:|---|"]
    for name, p in props.items():
        notes = [x for x in (cell(p.get("description")), constraints(p)) if x]
        if "default" in p and p["default"] is not None:
            notes.append(f"default `{json.dumps(p['default'], ensure_ascii=False)}`")
        rows.append(f"| `{name}` | {type_of(p)} | {'yes' if name in req else ''} | {'; '.join(notes)} |")
    return rows


def body_lines(op: dict, schemas: dict) -> list[str]:
    rb = op.get("requestBody")
    if not rb:
        return []
    out = []
    for ctype, media in rb.get("content", {}).items():
        s = media.get("schema", {})
        req = ", required" if rb.get("required") else ""
        if ctype == "application/json":  # JSON schemas are listed once in the Schemas section
            out += [f"**Request body** (`{ctype}`{req}): {type_of(s)}", ""]
        else:  # form fields are listed here
            out += [f"**Request body** (`{ctype}`{req}), fields:", ""] + fields_table(s, schemas) + [""]
    return out


def params_lines(op: dict, skip=("x-api-key",)) -> list[str]:
    ps = [p for p in op.get("parameters", []) if p["name"].lower() not in skip]
    if not ps:
        return []
    out = ["| Parameter | In | Type | Required | Notes |", "|---|---|---|:-:|---|"]
    for p in ps:
        s = p.get("schema", {})
        notes = [x for x in (cell(p.get("description")), constraints(s)) if x]
        if s.get("default") is not None:
            notes.append(f"default `{json.dumps(s['default'], ensure_ascii=False)}`")
        out.append(f"| `{p['name']}` | {p['in']} | {type_of(s)} | {'yes' if p.get('required') else ''} | {'; '.join(notes)} |")
    return out + [""]


def responses_lines(op: dict) -> list[str]:
    out = []
    for code, r in op.get("responses", {}).items():
        if code == "422":
            continue  # same for every endpoint, explained in the conventions
        content = r.get("content", {})
        kinds = [f"{type_of(m.get('schema', {}))} (`{ct}`)" if ct != "application/json"
                 else type_of(m.get("schema", {})) for ct, m in content.items()]
        out.append(f"`{code}` {r.get('description', '')}" + (f": {', '.join(kinds)}" if kinds else ""))
    return ["**Responses:** " + " · ".join(out), ""] if out else []


def anchor(text: str) -> str:
    """GitHub heading anchor: lower case, spaces -> '-', punctuation dropped (letters, digits, '-', '_' kept)."""
    return "".join(ch for ch in text.lower().replace(" ", "-") if ch.isalnum() or ch in "-_")


def render_api(title: str, data: dict, intro: list[str], access_note: dict, suffix: str = "") -> list[str]:
    o, access = data["openapi"], data["access"]
    schemas = o.get("components", {}).get("schemas", {})
    tags = [t["name"] for t in o.get("tags", [])]
    tag_desc = {t["name"]: t.get("description", "") for t in o.get("tags", [])}
    ops = []
    for path, methods in o["paths"].items():
        for m, op in methods.items():
            tag = (op.get("tags") or ["other"])[0]
            if tag not in tags:
                tags.append(tag)
            ops.append((tag, path, m.upper(), op))
    lines = [f"## {title}", ""] + intro + [""]
    lines += ["| Method | Path | Access | Summary |", "|---|---|---|---|"]
    for tag in tags:
        for t, path, m, op in ops:
            if t == tag:
                lines.append(f"| {m} | [`{path}`](#{anchor(m + ' ' + path + suffix)}) | {access_note[access.get(f'{m} {path}', '?')]} | "
                             f"{cell(op.get('description', '').split(chr(10))[0])} |")
    lines.append("")
    for tag in tags:
        lines += [f"### {tag}", ""] + ([tag_desc[tag], ""] if tag_desc.get(tag) else [])
        for t, path, m, op in ops:
            if t != tag:
                continue
            lines += [f"#### {m} {path}{suffix}", "", f"**Access:** {access_note[access.get(f'{m} {path}', '?')]}", ""]
            if op.get("description"):
                lines += [op["description"], ""]
            lines += params_lines(op) + body_lines(op, schemas) + responses_lines(op)
    return lines, schemas


def render_schemas(schemas: dict, prefix: str) -> list[str]:
    lines = []
    for name in sorted(schemas):
        if name in ("HTTPValidationError", "ValidationError") or name.startswith("Body_"):
            continue
        s = schemas[name]
        lines += [f'<a id="schema-{name.lower()}"></a>', f"#### {name}", ""]
        if s.get("description"):
            lines += [cell(s["description"]), ""]
        if "enum" in s:
            lines += ["One of: " + ", ".join(f"`{v}`" for v in s["enum"]), ""]
        lines += fields_table(s, schemas) + [""]
    return lines


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    backend = dump(ROOT / "backend", BACKEND_DUMP)
    ai = dump(ROOT / "ai", AI_DUMP)
    for name, d in (("backend-openapi.json", backend), ("ai-service-openapi.json", ai)):
        (OUT_DIR / name).write_text(json.dumps(d["openapi"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    n_b = sum(len(v) for v in backend["openapi"]["paths"].values())
    n_a = sum(len(v) for v in ai["openapi"]["paths"].values())
    lines = [
        "# API reference",
        "",
        "<!-- Generated by docs/tools/build_api_docs.py from the applications' OpenAPI schemas. Do not edit by hand. -->",
        "",
        f"Generated from the code: {n_b} backend endpoints, {n_a} AI-service endpoints. "
        "The raw OpenAPI 3 schemas are in [`docs/api/`](api/); the running servers also serve them "
        "interactively (backend: http://localhost:8000/docs and /redoc; AI service: http://localhost:8001/docs). "
        "Conventions, authentication and examples are explained in [API.md](API.md).",
        "",
        "Every endpoint that takes input can also answer `422` (invalid input); it is not repeated below.",
        "",
    ]
    b_lines, b_schemas = render_api(
        "Backend REST API (`/api/v1`, port 8000)", backend,
        ["Used by the React application. Access: **public** = no token; **signed in** = any valid "
         "`Authorization: Bearer <token>` (401 without); **ADMIN** = administrator token (403 for a client)."],
        {"public": "public", "signed in": "signed in", "ADMIN": "**ADMIN**", "?": "?"})
    a_lines, a_schemas = render_api(
        "AI service (internal, port 8001)", ai,
        ["Called only by the backend (`app/services/ai_client.py`). Every endpoint except `/health` requires the "
         "`X-API-Key` header, equal to `AI_SERVICE_API_KEY` in both `.env` files (401 otherwise)."],
        {"X-API-Key": "X-API-Key", "public": "public", "?": "?"}, suffix=" (AI service)")
    lines += b_lines + a_lines
    lines += ["## Schemas", "", "### Backend", ""] + render_schemas(b_schemas, "b")
    extra = {k: v for k, v in a_schemas.items() if k not in b_schemas}
    if extra:
        lines += ["### AI service", ""] + render_schemas(extra, "a")
    REFERENCE.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"{REFERENCE.relative_to(ROOT)}: {n_b} backend + {n_a} AI-service endpoints; schemas in docs/api/")


if __name__ == "__main__":
    sys.exit(main())
