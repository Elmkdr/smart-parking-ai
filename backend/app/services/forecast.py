"""Occupancy forecasts for app locations, from the AI service's forecaster.

Only locations linked to a car park that has real history in the datasets (its
camera_id is one of the forecaster's series) get a forecast; every other one
gets `available: false` with the reason — nothing is invented. Slot times are
read as local clock times in the app's time zone. Each served forecast is
stored in ai_predictions (one row per location, slot and model version).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AIPrediction, ParkingLocation
from app.services import ai_client
from app.services.ai_client import AIServiceError

_series_cache: dict[str, object] = {}


def forecast_series() -> list[str]:
    """Car parks the forecaster knows (asked once to the service, then cached)."""
    if "series" not in _series_cache:
        _series_cache["series"] = list(ai_client.forecast_info()["series"])
    return _series_cache["series"]  # type: ignore[return-value]


def _target(day: date, hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, time(h, m), tzinfo=get_settings().tz)


def location_forecast(db: Session, loc: ParkingLocation, day: date, total_spaces: int, store: bool = True) -> dict:
    out = {"location_id": loc.id, "date": day, "available": False, "points": []}
    if not loc.camera_id:
        return out | {"reason": "No occupancy history for this car park: predictions exist only for car parks "
                                "with real recorded data (dataset cameras)."}
    try:
        series = forecast_series()
    except AIServiceError as e:
        return out | {"reason": f"AI service unavailable: {e}"}
    if loc.camera_id not in series:
        return out | {"reason": "The forecaster has no history for this camera."}
    try:
        f = ai_client.forecast(loc.camera_id, day.isoformat())
    except AIServiceError as e:
        return out | {"reason": f"AI service unavailable: {e}"}
    points = []
    for p in f["points"]:
        rate = float(p["rate"])
        free = round((1 - rate) * total_spaces) if total_spaces else None
        points.append({"time": p["time"], "target_time": _target(day, p["time"]), "predicted_rate": rate,
                       "predicted_free": free})
    if store and points and total_spaces:
        rows = [{"location_id": loc.id, "target_time": p["target_time"], "predicted_rate": p["predicted_rate"],
                 "predicted_free": p["predicted_free"], "model_name": f["model"][:80],
                 "model_version": f["model_version"][:40]} for p in points]
        stmt = insert(AIPrediction).values(rows)
        db.execute(stmt.on_conflict_do_update(
            constraint="uq_ai_predictions_loc_time_version",
            set_={"predicted_rate": stmt.excluded.predicted_rate, "predicted_free": stmt.excluded.predicted_free,
                  "model_name": stmt.excluded.model_name}))
        db.commit()
    return out | {"available": True, "series": loc.camera_id, "day_type": f["day_type"], "model": f["model"],
                  "model_version": f["model_version"], "total_spaces": total_spaces, "points": points}


def rate_at(forecast: dict, moment: datetime) -> float | None:
    """Predicted rate of the 30-minute slot containing `moment` (None outside the predicted hours)."""
    if not forecast.get("available"):
        return None
    for p in forecast["points"]:
        if p["target_time"] <= moment < p["target_time"] + timedelta(minutes=30):
            return p["predicted_rate"]
    return None
