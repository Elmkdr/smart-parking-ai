"""Reservations: booking rules, pricing, conflicts, cancellation, life cycle."""
import threading
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from tests.conftest import window

URL = "/api/v1/reservations"


def book(client, headers, space_id, start, end, vehicle_id=None):
    body = {"space_id": space_id, "start_time": start, "end_time": end}
    if vehicle_id:
        body["vehicle_id"] = vehicle_id
    return client.post(URL, json=body, headers=headers)


def test_create_reservation_and_price(client, client_headers, location):
    start, end = window(24, 2.5)
    r = book(client, client_headers, location["spaces"][0]["id"], start, end)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "CONFIRMED"
    assert body["total_price"] == "6.00"  # 2.5 h -> 3 started hours x 2.00
    assert body["location"]["name"] == "Test Parking" and body["space"]["code"] == "S-01"

    q = client.get(f"/api/v1/locations/{location['id']}/quote", params={"start": start, "end": end}).json()
    assert q["billed_hours"] == 3 and q["total_price"] == "6.00"


def test_double_booking_rejected_and_adjacent_allowed(client, client_headers, other_client_headers, location):
    sid = location["spaces"][0]["id"]
    start, end = window(24, 2)
    assert book(client, client_headers, sid, start, end).status_code == 201

    s2, e2 = window(25, 2)  # overlaps the second hour
    r = book(client, other_client_headers, sid, s2, e2)
    assert r.status_code == 409 and "already reserved" in r.json()["detail"]

    s3, e3 = window(26, 1)  # starts exactly when the first ends: [) intervals do not overlap
    assert book(client, other_client_headers, sid, s3, e3).status_code == 201
    # another space at the same time is fine
    assert book(client, other_client_headers, location["spaces"][1]["id"], s2, e2).status_code == 201


def test_concurrent_double_booking_only_one_wins(client, client_headers, other_client_headers, location):
    """Two simultaneous requests for the same slot: the exclusion constraint guarantees one winner."""
    sid = location["spaces"][0]["id"]
    start, end = window(48, 1)
    results = []
    barrier = threading.Barrier(2)

    def worker(headers):
        with TestClient(app) as c:
            barrier.wait()
            results.append(book(c, headers, sid, start, end).status_code)

    threads = [threading.Thread(target=worker, args=(h,)) for h in (client_headers, other_client_headers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]


def test_cancel_frees_the_slot(client, client_headers, other_client_headers, location):
    sid = location["spaces"][0]["id"]
    start, end = window(24, 1)
    rid = book(client, client_headers, sid, start, end).json()["id"]
    r = client.post(f"{URL}/{rid}/cancel", headers=client_headers)
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED" and r.json()["cancelled_at"]
    assert client.post(f"{URL}/{rid}/cancel", headers=client_headers).status_code == 409
    assert book(client, other_client_headers, sid, start, end).status_code == 201


def test_users_cannot_see_or_cancel_others_reservations(client, client_headers, other_client_headers, admin_headers, location):
    start, end = window(24, 1)
    rid = book(client, client_headers, location["spaces"][0]["id"], start, end).json()["id"]
    assert client.get(f"{URL}/{rid}", headers=other_client_headers).status_code == 404
    assert client.post(f"{URL}/{rid}/cancel", headers=other_client_headers).status_code == 404
    assert client.get(f"{URL}/me", headers=other_client_headers).json()["total"] == 0
    assert client.get(f"{URL}/{rid}", headers=admin_headers).status_code == 200


def test_booking_rules(client, client_headers, admin_headers, location):
    sid = location["spaces"][0]["id"]
    now = datetime.now(UTC)
    iso = lambda d: d.isoformat()  # noqa: E731
    cases = [
        (now - timedelta(hours=2), now - timedelta(hours=1), "past"),
        (now + timedelta(hours=1), now + timedelta(hours=26), "cannot exceed"),
        (now + timedelta(days=40), now + timedelta(days=40, hours=1), "days ahead"),
        (now + timedelta(hours=1), now + timedelta(hours=1, minutes=5), "at least 15 minutes"),
    ]
    for start, end, message in cases:
        r = book(client, client_headers, sid, iso(start), iso(end))
        assert r.status_code == 422 and message in r.json()["detail"], (message, r.text)

    # naive timestamps (no time zone) are refused
    r = client.post(URL, json={"space_id": sid, "start_time": "2030-01-01T10:00:00", "end_time": "2030-01-01T11:00:00"}, headers=client_headers)
    assert r.status_code == 422
    # end before start
    s, e = window(24, 1)
    assert book(client, client_headers, sid, e, s).status_code == 422
    # unknown space
    assert book(client, client_headers, 999999, s, e).status_code == 404
    # out-of-service space
    client.patch(f"/api/v1/spaces/{sid}", json={"status": "OUT_OF_SERVICE"}, headers=admin_headers)
    r = book(client, client_headers, sid, s, e)
    assert r.status_code == 422 and "out of service" in r.json()["detail"]
    # inactive location
    client.patch(f"/api/v1/locations/{location['id']}", json={"is_active": False}, headers=admin_headers)
    r = book(client, client_headers, location["spaces"][1]["id"], s, e)
    assert r.status_code == 422


def test_opening_hours_enforced(client, admin_headers, client_headers):
    r = client.post(
        "/api/v1/locations",
        json={"name": "Day Lot", "address": "Street 2", "city": "Monastir", "latitude": 35.7, "longitude": 10.8,
              "hourly_rate": "1.00", "opening_time": "08:00", "closing_time": "18:00"},
        headers=admin_headers,
    )
    loc = r.json()
    sid = client.post(f"/api/v1/locations/{loc['id']}/spaces", json={"code": "D-1"}, headers=admin_headers).json()["id"]
    # Africa/Tunis is UTC+1 (no DST): 09:00-11:00 local = 08:00-10:00 UTC, two days from now
    day = (datetime.now(UTC) + timedelta(days=2)).date()
    ok = book(client, client_headers, sid, f"{day}T09:00:00+01:00", f"{day}T11:00:00+01:00")
    assert ok.status_code == 201, ok.text
    late = book(client, client_headers, sid, f"{day}T17:00:00+01:00", f"{day}T19:00:00+01:00")
    assert late.status_code == 422 and "open from 08:00 to 18:00" in late.json()["detail"]


def test_vehicle_rules(client, client_headers, other_client_headers, location):
    v = client.post("/api/v1/vehicles", json={"plate_number": "123 tun 4567", "brand": "Kia"}, headers=client_headers)
    assert v.status_code == 201 and v.json()["plate_number"] == "123 TUN 4567"
    vid = v.json()["id"]
    assert client.post("/api/v1/vehicles", json={"plate_number": "123 TUN 4567"}, headers=other_client_headers).status_code == 409

    start, end = window(24, 2)
    r = book(client, client_headers, location["spaces"][0]["id"], start, end, vehicle_id=vid)
    assert r.status_code == 201 and r.json()["vehicle_plate"] == "123 TUN 4567"
    # the same car cannot be parked in two spaces at the same time
    r = book(client, client_headers, location["spaces"][1]["id"], start, end, vehicle_id=vid)
    assert r.status_code == 409 and "vehicle" in r.json()["detail"]
    # someone else's vehicle cannot be used
    r = book(client, other_client_headers, location["spaces"][2]["id"], start, end, vehicle_id=vid)
    assert r.status_code == 404


def test_life_cycle_active_completed_and_current(client, db, client_headers, location):
    me = client.get("/api/v1/auth/me", headers=client_headers).json()
    s1, s2, s3 = (s["id"] for s in location["spaces"])
    # A reservation starting now becomes ACTIVE.
    start, end = window(0, 1)
    rid = book(client, client_headers, s1, start, end).json()["id"]
    # A past reservation inserted directly (history) must become COMPLETED.
    db.execute(
        text(
            "INSERT INTO reservations (user_id, space_id, start_time, end_time, status, total_price) "
            "VALUES (:u, :s, now() - interval '3 hours', now() - interval '1 hour', 'CONFIRMED', 4)"
        ),
        {"u": me["id"], "s": s2},
    )
    db.commit()
    s_up, e_up = window(30, 1)
    up = book(client, client_headers, s3, s_up, e_up).json()["id"]

    statuses = {r["id"]: r["status"] for r in client.get(f"{URL}/me", headers=client_headers).json()["items"]}
    assert statuses[rid] == "ACTIVE" and statuses[up] == "CONFIRMED"
    assert sorted(statuses.values()) == ["ACTIVE", "COMPLETED", "CONFIRMED"]

    current = client.get(f"{URL}/me/current", headers=client_headers).json()
    assert current["id"] == rid  # the one in progress wins over the upcoming one
    # a started reservation cannot be cancelled by the client
    assert client.post(f"{URL}/{rid}/cancel", headers=client_headers).status_code == 403

    # history filter + pagination
    page = client.get(f"{URL}/me", params={"status": "COMPLETED", "limit": 1}, headers=client_headers).json()
    assert page["total"] == 1 and len(page["items"]) == 1


def test_space_reserved_now_shows_in_availability(client, client_headers, location):
    sid = location["spaces"][0]["id"]
    start, end = window(0, 1)
    book(client, client_headers, sid, start, end)
    a = client.get(f"/api/v1/locations/{location['id']}").json()["availability"]
    assert a["reserved_spaces"] == 1 and a["free_spaces"] == 2
    spaces = {s["id"]: s for s in client.get(f"/api/v1/locations/{location['id']}/spaces").json()}
    assert spaces[sid]["is_reserved_now"] and not spaces[sid]["is_available"]
    # the same space is available tomorrow
    s, e = window(24, 1)
    spaces = {x["id"]: x for x in client.get(f"/api/v1/locations/{location['id']}/spaces", params={"start": s, "end": e}).json()}
    assert spaces[sid]["is_available"]


def test_admin_manages_reservations(client, admin_headers, client_headers, location):
    start, end = window(24, 1)
    rid = book(client, client_headers, location["spaces"][0]["id"], start, end).json()["id"]
    page = client.get(URL, params={"q": "client one"}, headers=admin_headers).json()
    assert page["total"] == 1 and page["items"][0]["user_email"] == "client@example.com"
    assert client.get(URL, params={"location_id": location["id"] + 1}, headers=admin_headers).json()["total"] == 0

    r = client.patch(f"{URL}/{rid}/status", json={"status": "ACTIVE"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["status"] == "ACTIVE"
    r = client.patch(f"{URL}/{rid}/status", json={"status": "CONFIRMED"}, headers=admin_headers)
    assert r.status_code == 409  # going backwards is not allowed
    r = client.patch(f"{URL}/{rid}/status", json={"status": "CANCELLED"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["cancelled_at"]
    r = client.patch(f"{URL}/{rid}/status", json={"status": "ACTIVE"}, headers=admin_headers)
    assert r.status_code == 409  # CANCELLED is final


def test_delete_protection_with_reservations(client, admin_headers, client_headers, location):
    sid = location["spaces"][0]["id"]
    start, end = window(24, 1)
    book(client, client_headers, sid, start, end)
    assert client.delete(f"/api/v1/spaces/{sid}", headers=admin_headers).status_code == 409
    assert client.delete(f"/api/v1/locations/{location['id']}", headers=admin_headers).status_code == 409
    me = client.get("/api/v1/auth/me", headers=client_headers).json()
    assert client.delete(f"/api/v1/users/{me['id']}", headers=admin_headers).status_code == 409
