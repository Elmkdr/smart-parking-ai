"""Admin dashboard statistics."""
from sqlalchemy import text
from tests.conftest import window


def test_overview_revenue_and_activity(client, admin_headers, client_headers, location):
    s1, s2, s3 = (s["id"] for s in location["spaces"])
    client.patch(f"/api/v1/spaces/{s3}", json={"status": "OCCUPIED"}, headers=admin_headers)
    now_s, now_e = window(0, 2)
    client.post("/api/v1/reservations", json={"space_id": s1, "start_time": now_s, "end_time": now_e}, headers=client_headers)
    up_s, up_e = window(24, 1)
    rid = client.post("/api/v1/reservations", json={"space_id": s2, "start_time": up_s, "end_time": up_e}, headers=client_headers).json()["id"]
    c_s, c_e = window(30, 1)
    cancelled = client.post("/api/v1/reservations", json={"space_id": s2, "start_time": c_s, "end_time": c_e}, headers=client_headers).json()["id"]
    client.post(f"/api/v1/reservations/{cancelled}/cancel", headers=client_headers)

    o = client.get("/api/v1/stats/overview", headers=admin_headers).json()
    assert o["total_locations"] == 1 and o["total_spaces"] == 3
    assert (o["occupied_spaces"], o["reserved_spaces"], o["free_spaces"]) == (1, 1, 1)
    assert o["occupancy_rate"] == round(2 / 3, 4)
    assert o["active_reservations"] == 1 and o["upcoming_reservations"] == 1
    assert o["total_users"] == 2
    # only bookings starting today or earlier count (tomorrow's 2.00 is not earned yet; cancelled excluded)
    assert o["revenue_total"] == "4.00" and o["revenue_last_30_days"] == "4.00"

    series = client.get("/api/v1/stats/revenue", params={"days": 7}, headers=admin_headers).json()
    assert len(series) == 7  # zero-filled, ends today
    # only today's 4.00 is in the past-7-days window; tomorrow's booking is not
    assert sum(float(p["revenue"]) for p in series) == 4.0
    # the KPI tile and the 30-day chart use the same window, so they always agree
    series30 = client.get("/api/v1/stats/revenue", params={"days": 30}, headers=admin_headers).json()
    assert f'{sum(float(p["revenue"]) for p in series30):.2f}' == o["revenue_last_30_days"]

    per_loc = client.get("/api/v1/stats/locations", headers=admin_headers).json()
    assert per_loc[0]["name"] == "Test Parking" and per_loc[0]["occupancy_rate"] == round(2 / 3, 4)

    events = client.get("/api/v1/stats/activity", headers=admin_headers).json()
    kinds = [(e["reservation_id"], e["event"]) for e in events]
    assert (cancelled, "cancelled") in kinds and (rid, "created") in kinds
    assert kinds[0] == (cancelled, "cancelled")  # newest first

    history = client.get("/api/v1/stats/occupancy", params={"location_id": location["id"]}, headers=admin_headers).json()
    assert history and all(p["source"] == "RESERVATION" for p in history)


def test_occupancy_timeline_counts_booked_spaces_per_hour(client, admin_headers, client_headers, location):
    s1, s2, _ = (s["id"] for s in location["spaces"])
    # 2 spaces booked in the hour starting 2 h from now, 1 space in the following hour
    a, b = window(2, 2)
    c_, d = window(2, 1)
    client.post("/api/v1/reservations", json={"space_id": s1, "start_time": a, "end_time": b}, headers=client_headers)
    client.post("/api/v1/reservations", json={"space_id": s2, "start_time": c_, "end_time": d}, headers=client_headers)

    pts = client.get("/api/v1/stats/occupancy-timeline", params={"past_hours": 1, "future_hours": 6}, headers=admin_headers).json()
    assert len(pts) == 7 and all(p["total_spaces"] == 3 for p in pts)
    assert pts[0]["is_future"] is False and pts[-1]["is_future"] is True
    booked = [p["booked_spaces"] for p in pts]
    assert max(booked) == 2 and booked[-1] == 0
    assert max(p["occupancy_rate"] for p in pts) == round(2 / 3, 4)
    # per-location filter
    other = client.get("/api/v1/stats/occupancy-timeline", params={"location_id": location["id"] + 999}, headers=admin_headers).json()
    assert all(p["total_spaces"] == 0 and p["booked_spaces"] == 0 for p in other)


def test_sample_activity_is_flagged_and_removable(client, admin_headers, location, db):
    from app import sample_activity

    sample_activity.add_sample_activity(db)
    o = client.get("/api/v1/stats/overview", headers=admin_headers).json()
    assert o["sample_reservations"] > 0
    # generated bookings never overlap on a space (exclusion constraint would reject them otherwise)
    overlaps = db.execute(text(
        "SELECT count(*) FROM reservations a JOIN reservations b ON a.space_id = b.space_id AND a.id < b.id "
        "WHERE a.status <> 'CANCELLED' AND b.status <> 'CANCELLED' "
        "AND tstzrange(a.start_time, a.end_time) && tstzrange(b.start_time, b.end_time)")).scalar()
    assert overlaps == 0
    # demo accounts cannot be logged into with any guessable password
    r = client.post("/api/v1/auth/login", json={"email": "demo.client01@example.com", "password": "Secret123"})
    assert r.status_code == 401
    sample_activity.add_sample_activity(db)  # idempotent: no duplicates
    sample_activity.remove_sample_activity(db)
    o = client.get("/api/v1/stats/overview", headers=admin_headers).json()
    assert o["sample_reservations"] == 0 and o["total_users"] == 1  # only the admin remains
