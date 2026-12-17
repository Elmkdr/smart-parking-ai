"""One-time PostgreSQL setup for Smart Parking AI. Run it yourself, in a terminal:

    cd smart-parking-ai/backend
    .venv\\Scripts\\python ..\\database\\setup_database.py

What it does (idempotent, safe to re-run):
  1. asks for the PostgreSQL superuser password with a hidden prompt (never stored);
  2. creates a least-privilege login role `smart_parking_app` (not superuser) with a
     random password, or resets that password if the role already exists;
  3. creates the databases `smart_parking` and `smart_parking_test` owned by that role
     and enables the `btree_gist` extension (used by the no-double-booking constraint);
  4. writes backend/.env from .env.example with the connection URLs and a random
     JWT secret and admin password. Values are never printed to the screen.
"""
from __future__ import annotations

import getpass
import secrets
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = ROOT / "backend" / ".env.example"
ENV_FILE = ROOT / "backend" / ".env"

APP_ROLE = "smart_parking_app"
DATABASES = ("smart_parking", "smart_parking_test")


def ask(prompt: str, default: str) -> str:
    value = input(f"{prompt} [{default}]: ").strip()
    return value or default


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                key, _, val = line.partition("=")
                values[key.strip()] = val.strip()
    return values


def write_env(updates: dict[str, str]) -> None:
    """Rewrite .env from the template, keeping values already present in .env."""
    current = read_env(ENV_FILE)
    lines = []
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key = line.partition("=")[0].strip()
            if key in updates:
                line = f"{key}={updates[key]}"
            elif key in current:
                line = f"{key}={current[key]}"
        lines.append(line)
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    print("Smart Parking AI - PostgreSQL setup\n")
    host = ask("PostgreSQL host", "localhost")
    port = ask("PostgreSQL port", "5432")
    admin_user = ask("Superuser name", "postgres")
    admin_password = getpass.getpass(f"Password for '{admin_user}' (hidden): ")

    app_password = secrets.token_urlsafe(24)
    admin_conninfo = dict(host=host, port=port, user=admin_user, password=admin_password)

    try:
        with psycopg.connect(dbname="postgres", autocommit=True, **admin_conninfo) as conn:
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            conn.execute(
                sql.SQL(verb + " ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
                    sql.Identifier(APP_ROLE), sql.Literal(app_password)
                )
            )
            print(f"- role {APP_ROLE}: {'password reset' if exists else 'created'}")
            for db in DATABASES:
                if conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db,)).fetchone():
                    print(f"- database {db}: already exists")
                else:
                    conn.execute(
                        sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8'").format(
                            sql.Identifier(db), sql.Identifier(APP_ROLE)
                        )
                    )
                    print(f"- database {db}: created")

        for db in DATABASES:
            with psycopg.connect(dbname=db, autocommit=True, **admin_conninfo) as conn:
                conn.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
                conn.execute(sql.SQL("GRANT ALL ON SCHEMA public TO {}").format(sql.Identifier(APP_ROLE)))
            print(f"- {db}: btree_gist enabled")
    except psycopg.OperationalError as exc:
        print(f"\nConnection failed: {exc}")
        return 1

    current = read_env(ENV_FILE)
    base = f"postgresql+psycopg://{APP_ROLE}:{app_password}@{host}:{port}"
    write_env(
        {
            "DATABASE_URL": f"{base}/smart_parking",
            "TEST_DATABASE_URL": f"{base}/smart_parking_test",
            "JWT_SECRET_KEY": current.get("JWT_SECRET_KEY") or secrets.token_urlsafe(48),
            "ADMIN_PASSWORD": current.get("ADMIN_PASSWORD") or secrets.token_urlsafe(12),
            "AI_SERVICE_API_KEY": current.get("AI_SERVICE_API_KEY") or secrets.token_urlsafe(32),
        }
    )
    print(f"\nDone. Credentials written to {ENV_FILE} (not displayed).")
    print("The initial admin login is ADMIN_EMAIL / ADMIN_PASSWORD in that file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
