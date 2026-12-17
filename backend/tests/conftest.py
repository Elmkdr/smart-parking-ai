"""Test fixtures.

The tests run against the dedicated TEST_DATABASE_URL database (never the main
one): the schema is rebuilt with the real Alembic migrations at session start,
and every table is emptied before each test.
"""
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from dotenv import dotenv_values

BACKEND = Path(__file__).resolve().parents[1]

# Point the application at the test database BEFORE the app modules are imported.
_env = dotenv_values(BACKEND / ".env")
_test_url = os.environ.get("TEST_DATABASE_URL") or _env.get("TEST_DATABASE_URL")
if not _test_url or "CHANGE_ME" in _test_url:
    pytest.exit("TEST_DATABASE_URL is not configured (run database/setup_database.py)", returncode=2)
if _test_url == (os.environ.get("DATABASE_URL") or _env.get("DATABASE_URL")):
    pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL: tests empty the tables", returncode=2)
os.environ["DATABASE_URL"] = _test_url

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.rate_limit import login_throttle  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User, UserRole  # noqa: E402

TABLES = "detection_runs, ai_predictions, occupancy_records, reservations, vehicles, parking_spaces, parking_locations, users"
PASSWORD = "Secret123"


@pytest.fixture(scope="session", autouse=True)
def migrated_schema():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    # env.py reads the URL from the settings, i.e. DATABASE_URL = the test database.
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables():
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    login_throttle._failures.clear()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_user(email: str, role: UserRole = UserRole.CLIENT, name: str = "Test User") -> User:
    with SessionLocal() as s:
        u = User(email=email, password_hash=hash_password(PASSWORD), full_name=name, role=role)
        s.add(u)
        s.commit()
        s.refresh(u)
        return u


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin_headers(client):
    make_user("admin@example.com", UserRole.ADMIN, "Admin")
    return login(client, "admin@example.com")


@pytest.fixture
def client_headers(client):
    make_user("client@example.com", UserRole.CLIENT, "Client One")
    return login(client, "client@example.com")


@pytest.fixture
def other_client_headers(client):
    make_user("other@example.com", UserRole.CLIENT, "Client Two")
    return login(client, "other@example.com")


@pytest.fixture
def location(client, admin_headers):
    """A 24h location with 3 spaces S-01..S-03, rate 2.00/h."""
    r = client.post(
        "/api/v1/locations",
        json={
            "name": "Test Parking",
            "address": "1 Test Street",
            "city": "Monastir",
            "latitude": 35.77,
            "longitude": 10.82,
            "hourly_rate": "2.00",
            "is_24h": True,
        },
        headers=admin_headers,
    )
    assert r.status_code == 201, r.text
    loc = r.json()
    r = client.post(
        f"/api/v1/locations/{loc['id']}/spaces/bulk", json={"prefix": "S", "count": 3}, headers=admin_headers
    )
    assert r.status_code == 201, r.text
    loc["spaces"] = r.json()
    return loc


def window(start_in_hours: float, duration_hours: float) -> tuple[str, str]:
    """ISO timestamps for a window starting `start_in_hours` from now (minute-rounded)."""
    base = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(hours=start_in_hours)
    return base.isoformat(), (base + timedelta(hours=duration_hours)).isoformat()
