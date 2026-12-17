"""Forecasts and recommendations. The AI service is replaced by a fake with a
known day profile, so these tests check the backend's own logic: which car
parks get a prediction, storage in ai_predictions, and the recommendation score
(the real forecaster is tested in ai/tests and end-to-end)."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.models import AIPrediction, ParkingLocation
from app.services import ai_client
from app.services import forecast as fc
from app.services.ai_client import AIServiceError

MONDAY = date(2027, 1, 4)
SATURDAY = date(2027, 1, 9)


def _at(day: date, hh: int, mm: int = 0) -> str:
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=get_settings().tz).isoformat()


def fake_forecast(series, day):
    weekend = date.fromisoformat(day).weekday() >= 5
    return {"series": series, "date": day, "day_type": "weekend" if weekend else "weekday",
            "model": "B1 car park × day type × slot", "model_version": "phase7-v1", "slot_minutes": 30,
            "points": [{"time": f"{m // 60:02d}:{m % 60:02d}", "slot_min": m, "rate": 0.1 if weekend else 0.9}
                       for m in range(480, 1081, 30)]}


@pytest.fixture
def fake_ai(monkeypatch):
    fc._series_cache.clear()
    monkeypatch.setattr(ai_client, "forecast_info", lambda: {"series": ["pklot-ufpr05"], "version": "phase7-v1"})
    monkeypatch.setattr(ai_client, "forecast", fake_forecast)
    yield
    fc._series_cache.clear()


@pytest.fixture
def ai_down(monkeypatch):
    fc._series_cache.clear()

    def down(*a):
        raise AIServiceError("The AI service is not reachable")
    monkeypatch.setattr(ai_client, "forecast_info", down)
    monkeypatch.setattr(ai_client, "forecast", down)
    yield
    fc._series_cache.clear()


@pytest.fixture
def camera_lot(client, admin_headers, db):
    """A 24h car park linked to the UFPR05 history: 4 spaces, rate 1.00/h, ~1.1 km from the test location."""
    r = client.post("/api/v1/locations", json={
        "name": "Camera Lot", "address": "2 Camera Road", "city": "Monastir", "latitude": 35.78,
        "longitude": 10.82, "hourly_rate": "1.00", "is_24h": True}, headers=admin_headers)
    assert r.status_code == 201, r.text
    loc = r.json()
    assert client.post(f"/api/v1/locations/{loc['id']}/spaces/bulk", json={"prefix": "C", "count": 4},
                       headers=admin_headers).status_code == 201
    db.get(ParkingLocation, loc["id"]).camera_id = "pklot-ufpr05"
    db.commit()
    return loc


def _stored(db, loc_id):
    return db.scalar(select(func.count()).select_from(AIPrediction).where(AIPrediction.location_id == loc_id))


def test_forecast_only_for_car_parks_with_history(client, location, fake_ai, db):
    r = client.get(f"/api/v1/locations/{location['id']}/forecast", params={"date": MONDAY.isoformat()})
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False and "history" in body["reason"] and body["points"] == []
    assert _stored(db, location["id"]) == 0


def test_forecast_for_camera_lot_is_served_and_stored_once(client, camera_lot, fake_ai, db):
    url = f"/api/v1/locations/{camera_lot['id']}/forecast"
    body = client.get(url, params={"date": MONDAY.isoformat()}).json()
    assert body["available"] and body["day_type"] == "weekday" and body["total_spaces"] == 4
    assert len(body["points"]) == 21 and body["points"][0]["time"] == "08:00"
    p = body["points"][4]  # 10:00
    assert p["predicted_rate"] == 0.9 and p["predicted_free"] == 0  # round(0.1 * 4)
    assert datetime.fromisoformat(p["target_time"]) == datetime.fromisoformat(_at(MONDAY, 10))
    assert _stored(db, camera_lot["id"]) == 21
    client.get(url, params={"date": MONDAY.isoformat()})  # same day again: updated, not duplicated
    assert _stored(db, camera_lot["id"]) == 21
    sat = client.get(url, params={"date": SATURDAY.isoformat()}).json()
    assert sat["day_type"] == "weekend" and sat["points"][4]["predicted_free"] == 4  # round(0.9 * 4)


def test_forecast_says_when_the_service_is_down(client, camera_lot, ai_down, db):
    body = client.get(f"/api/v1/locations/{camera_lot['id']}/forecast", params={"date": MONDAY.isoformat()}).json()
    assert body["available"] is False and "unavailable" in body["reason"]
    assert _stored(db, camera_lot["id"]) == 0


def test_forecast_unknown_or_inactive_location(client, location, admin_headers, fake_ai):
    assert client.get("/api/v1/locations/999999/forecast").status_code == 404
    client.patch(f"/api/v1/locations/{location['id']}", json={"is_active": False}, headers=admin_headers)
    assert client.get(f"/api/v1/locations/{location['id']}/forecast").status_code == 404
    assert client.get(f"/api/v1/locations/{location['id']}/forecast", params={"date": "2027-13-01"}).status_code == 422


def test_recommendation_score_is_explained(client, location, camera_lot, fake_ai):
    # user at the test location; Monday 10:00 -> camera lot predicted 90 % occupied
    r = client.get("/api/v1/recommendations", params={"lat": 35.77, "lng": 10.82, "at": _at(MONDAY, 10)})
    assert r.status_code == 200, r.text
    items = {i["name"]: i for i in r.json()["items"]}
    near, cam = items["Test Parking"], items["Camera Lot"]

    # test location: no history -> predicted is missing and the other weights are renormalised
    assert near["missing"] == ["predicted"] and near["predicted_rate"] is None
    c = near["components"]
    assert c["distance"]["value"] == 1.0 and c["free_now"]["value"] == 1.0 and c["price"]["value"] == 0.5
    assert c["distance"]["weight"] == pytest.approx(0.4 / 0.85, abs=1e-4) and c["predicted"]["weight"] == 0
    assert near["score"] == pytest.approx((0.4 + 0.3 + 0.15 * 0.5) / 0.85, abs=1e-4)

    # camera lot: all four components
    d = cam["distance_km"]
    assert 1.0 < d < 1.2 and cam["missing"] == [] and cam["predicted_rate"] == 0.9
    assert cam["components"]["predicted"]["value"] == pytest.approx(0.1)
    assert "90 % occupied at 10:00" in cam["components"]["predicted"]["detail"]
    expected = 0.4 / (1 + d / 2) + 0.3 * 1 + 0.15 * 1 + 0.15 * 0.1
    assert cam["score"] == pytest.approx(expected, abs=1e-3)
    assert [i["rank"] for i in r.json()["items"]] == [1, 2] and r.json()["items"][0]["name"] == "Test Parking"


def test_prediction_changes_the_ranking(client, location, camera_lot, fake_ai):
    """Weekend 10:00 -> camera lot predicted 10 % occupied; with price and prediction weighted it wins."""
    params = {"lat": 35.77, "lng": 10.82, "w_distance": 0, "w_free_now": 0, "w_price": 0.5, "w_predicted": 0.5}
    weekday = client.get("/api/v1/recommendations", params=params | {"at": _at(MONDAY, 10)}).json()["items"]
    weekend = client.get("/api/v1/recommendations", params=params | {"at": _at(SATURDAY, 10)}).json()["items"]
    cam_wd = next(i for i in weekday if i["name"] == "Camera Lot")
    cam_we = next(i for i in weekend if i["name"] == "Camera Lot")
    assert cam_we["score"] > cam_wd["score"]
    assert weekend[0]["name"] == "Camera Lot"
    # outside the predicted hours (20:00) there is no prediction, and the result says so
    late = client.get("/api/v1/recommendations", params=params | {"at": _at(MONDAY, 20)}).json()["items"]
    assert next(i for i in late if i["name"] == "Camera Lot")["missing"] == ["predicted"]


def test_recommendations_filters_and_validation(client, admin_headers, location, fake_ai):
    r = client.post("/api/v1/locations", json={
        "name": "Day Lot", "address": "3 Day Street", "city": "Monastir", "latitude": 35.771, "longitude": 10.821,
        "hourly_rate": "1.50", "opening_time": "08:00", "closing_time": "18:00"}, headers=admin_headers)
    day_lot = r.json()
    client.post(f"/api/v1/locations/{day_lot['id']}/spaces/bulk", json={"prefix": "D", "count": 2},
                headers=admin_headers)
    names = lambda at: [i["name"] for i in client.get("/api/v1/recommendations", params={"at": at}).json()["items"]]  # noqa: E731
    assert "Day Lot" in names(_at(MONDAY, 10)) and "Day Lot" not in names(_at(MONDAY, 22))  # closed at 22:00
    no_pos = client.get("/api/v1/recommendations", params={"at": _at(MONDAY, 10)}).json()["items"][0]
    assert no_pos["distance_km"] is None and "distance" in no_pos["missing"]
    far = client.get("/api/v1/recommendations", params={"lat": 36.8, "lng": 10.18, "max_distance_km": 5}).json()
    assert far["items"] == []
    assert client.get("/api/v1/recommendations", params={"lat": 35.0}).status_code == 422
    zero = {"w_distance": 0, "w_free_now": 0, "w_price": 0, "w_predicted": 0}
    assert client.get("/api/v1/recommendations", params=zero).status_code == 422
    assert client.get("/api/v1/recommendations", params={"w_price": 2}).status_code == 422
    assert client.get("/api/v1/recommendations", params={"at": "2027-01-04T10:00:00"}).status_code == 422  # no offset


def test_model_endpoints_are_admin_only(client, client_headers, admin_headers, fake_ai, ai_down):
    assert client.get("/api/v1/ai/forecast/info").status_code == 401
    assert client.get("/api/v1/ai/forecast/info", headers=client_headers).status_code == 403
    r = client.get("/api/v1/ai/forecast/pklot-ufpr05", params={"date": "2027-01-04"}, headers=admin_headers)
    assert r.status_code == 503 and "not reachable" in r.json()["detail"]


def test_model_endpoints_forward_the_service(client, admin_headers, fake_ai):
    r = client.get("/api/v1/ai/forecast/pklot-ufpr05", params={"date": "2027-01-09"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["day_type"] == "weekend"
    assert client.get("/api/v1/ai/forecast/info", headers=admin_headers).json()["series"] == ["pklot-ufpr05"]
    assert client.get("/api/v1/ai/forecast/pklot-ufpr05", headers=admin_headers).status_code == 422


def test_one_slot_window(fake_ai):
    f = {"available": True, "points": [{"target_time": datetime.fromisoformat(_at(MONDAY, 10)), "predicted_rate": 0.4}]}
    t = datetime.fromisoformat(_at(MONDAY, 10))
    assert fc.rate_at(f, t) == 0.4 and fc.rate_at(f, t + timedelta(minutes=29)) == 0.4
    assert fc.rate_at(f, t + timedelta(minutes=30)) is None and fc.rate_at({"available": False}, t) is None
