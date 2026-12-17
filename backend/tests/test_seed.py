"""Seed helpers: removing the end-to-end test accounts touches nothing else."""
from sqlalchemy import func, select

from app.models import Reservation, User
from app.seed import remove_e2e_accounts
from tests.conftest import login, make_user, window


def test_remove_e2e_accounts_only_removes_them(client, location, db):
    make_user("e2e.1797452388677@example.com")
    make_user("keep.me@example.com")
    for email in ("e2e.1797452388677@example.com", "keep.me@example.com"):
        h = login(client, email)
        start, end = window(2, 1)
        sid = location["spaces"][0 if email.startswith("e2e") else 1]["id"]
        r = client.post("/api/v1/reservations", json={"space_id": sid, "start_time": start, "end_time": end}, headers=h)
        assert r.status_code == 201, r.text
    client.post("/api/v1/vehicles", json={"plate_number": "E2E 0001", "vehicle_type": "CAR"},
                headers=login(client, "e2e.1797452388677@example.com"))
    counts = remove_e2e_accounts(db)
    assert counts == {"accounts": 1, "reservations": 1, "vehicles": 1}
    emails = set(db.scalars(select(User.email)))
    assert "keep.me@example.com" in emails and not any(e.startswith("e2e.") for e in emails)
    assert db.scalar(select(func.count()).select_from(Reservation)) == 1
    assert remove_e2e_accounts(db) == {"accounts": 0, "reservations": 0, "vehicles": 0}
