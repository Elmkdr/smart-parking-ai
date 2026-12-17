"""Occupancy prediction and smart recommendations (Phase 7).

* GET /locations/{id}/forecast?date=   public: predicted occupancy per 30 minutes
* GET /recommendations?lat&lng&at      public: ranked car parks with the score explained
* GET /ai/forecast/info, /ai/forecast/{series}?date=   admin: the model itself
"""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import AdminUser, DbSession
from app.models import ParkingLocation
from app.schemas.forecast import LocationForecast, RecommendationResponse, Weights
from app.services import ai_client
from app.services import forecast as fc
from app.services import reservations as reservation_service
from app.services.ai_client import AIServiceError
from app.services.availability import empty_availability, haversine_km, is_open_at, location_availability

router = APIRouter(tags=["predictions & recommendations"])

DEFAULT_WEIGHTS = Weights(distance=0.4, free_now=0.3, price=0.15, predicted=0.15)
FORMULA = ("score = Σ weight × component / Σ weights of the components available for that car park; "
           "distance = 1 / (1 + km / 2); free_now = free spaces / spaces now; "
           "price = cheapest hourly rate among candidates / this rate; predicted = 1 − predicted occupied share")


@router.get("/locations/{location_id}/forecast", response_model=LocationForecast)
def location_forecast(location_id: int, db: DbSession, date: date | None = None):
    """Public: predicted occupied share of a car park for every 30 minutes of a day (default: today), with the predicted number of free spaces.

    Only car parks linked to a recorded car park (camera of the PKLot / CNR-EXT datasets) have a forecast; otherwise `available` is false and `reason` says why (nothing is invented). Served forecasts are stored in `ai_predictions`.
    """
    loc = db.get(ParkingLocation, location_id)
    if loc is None or not loc.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Parking location not found")
    day = date or reservation_service.utcnow().astimezone(get_settings().tz).date()
    total = location_availability(db, [loc.id]).get(loc.id, empty_availability()).total_spaces
    return fc.location_forecast(db, loc, day, total)


@router.get("/recommendations", response_model=RecommendationResponse)
def recommendations(
    db: DbSession,
    lat: float | None = Query(default=None, ge=-90, le=90, description="your position (distance is skipped without it)"),
    lng: float | None = Query(default=None, ge=-180, le=180),
    at: AwareDatetime | None = Query(default=None, description="arrival time (default: now)"),
    max_distance_km: float | None = Query(default=None, gt=0, le=500),
    w_distance: float = Query(default=DEFAULT_WEIGHTS.distance, ge=0, le=1),
    w_free_now: float = Query(default=DEFAULT_WEIGHTS.free_now, ge=0, le=1),
    w_price: float = Query(default=DEFAULT_WEIGHTS.price, ge=0, le=1),
    w_predicted: float = Query(default=DEFAULT_WEIGHTS.predicted, ge=0, le=1),
    limit: int = Query(default=5, ge=1, le=20),
):
    """Public: the best open car parks for an arrival time, with an explained score.

    score = Σ weight × component / Σ weights of the components available for that car park. Components (0–1, higher is better): distance = 1 / (1 + km / 2) (needs `lat`/`lng`); free_now = free spaces / spaces now; price = cheapest hourly rate among candidates / this rate; predicted = 1 − predicted occupied share at `at` (only car parks with a forecast, within its hours). Missing components are listed in `missing` and the other weights are scaled up to sum to 1.
    """
    if (lat is None) != (lng is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="give both lat and lng, or neither")
    weights = Weights(distance=w_distance, free_now=w_free_now, price=w_price, predicted=w_predicted)
    if sum(weights.model_dump().values()) <= 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="at least one weight must be positive")
    reservation_service.refresh_statuses(db)
    now = reservation_service.utcnow()
    at = at or now
    tz = get_settings().tz
    locs = [loc for loc in db.scalars(select(ParkingLocation).where(ParkingLocation.is_active.is_(True)))
            if is_open_at(loc, at)]
    avail = location_availability(db, [loc.id for loc in locs])
    cands = []
    for loc in locs:
        a = avail.get(loc.id, empty_availability())
        if a.total_spaces == 0:
            continue
        d = round(haversine_km(lat, lng, loc.latitude, loc.longitude), 2) if lat is not None else None
        if max_distance_km and d is not None and d > max_distance_km:
            continue
        cands.append((loc, a, d))
    if not cands:
        return {"at": at, "weights_requested": weights, "formula": FORMULA, "items": []}
    cheapest = min(float(loc.hourly_rate) for loc, _, _ in cands)
    local_at = at.astimezone(tz)
    items = []
    for loc, a, d in cands:
        rate = float(loc.hourly_rate)
        pred = fc.rate_at(fc.location_forecast(db, loc, local_at.date(), a.total_spaces, store=False), at) \
            if loc.camera_id else None
        comps = {
            "distance": (None if d is None else 1 / (1 + d / 2),
                         "position not given" if d is None else f"{d:.2f} km away"),
            "free_now": (a.free_spaces / a.total_spaces, f"{a.free_spaces} of {a.total_spaces} spaces free now"),
            "price": (1.0 if rate == 0 else cheapest / rate, f"{rate:.2f} per hour"),
            "predicted": (None if pred is None else 1 - pred,
                          "no prediction for this car park at that time" if pred is None
                          else f"predicted {round(100 * pred)} % occupied at {local_at:%H:%M}"),
        }
        w = weights.model_dump()
        used = sum(w[k] for k, (v, _) in comps.items() if v is not None)
        score = sum(w[k] * v for k, (v, _) in comps.items() if v is not None) / used if used else 0.0
        items.append({
            "location_id": loc.id, "name": loc.name, "city": loc.city, "address": loc.address,
            "hourly_rate": loc.hourly_rate, "distance_km": d, "free_spaces": a.free_spaces,
            "total_spaces": a.total_spaces, "predicted_rate": pred, "score": round(score, 4),
            "components": {k: {"value": None if v is None else round(v, 4),
                               "weight": round(w[k] / used, 4) if v is not None and used else 0.0, "detail": t}
                           for k, (v, t) in comps.items()},
            "missing": [k for k, (v, _) in comps.items() if v is None and w[k] > 0],
        })
    items.sort(key=lambda i: (-i["score"], i["distance_km"] if i["distance_km"] is not None else 0, i["name"]))
    for n, i in enumerate(items[:limit], 1):
        i["rank"] = n
    return {"at": at, "weights_requested": weights, "formula": FORMULA, "items": items[:limit]}


def _ai(call, *args):
    try:
        return call(*args)
    except AIServiceError as e:
        raise HTTPException(e.status_code, detail=str(e)) from None


@router.get("/ai/forecast/info")
def forecast_info(_: AdminUser):
    """The deployed forecaster: data period, hours covered, validation choice and measured test errors."""
    return _ai(ai_client.forecast_info)


@router.get("/ai/forecast/{series}")
def forecast_series(series: str, _: AdminUser, date: date):
    """Raw day profile for one of the dataset car parks (admin charts)."""
    return _ai(ai_client.forecast, series, date.isoformat())
