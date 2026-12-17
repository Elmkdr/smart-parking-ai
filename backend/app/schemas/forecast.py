from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class ForecastPoint(BaseModel):
    time: str  # HH:MM, local clock time of the car park
    target_time: datetime
    predicted_rate: float  # predicted occupied share 0..1
    predicted_free: int | None = None


class LocationForecast(BaseModel):
    location_id: int
    date: date
    available: bool
    reason: str | None = None
    series: str | None = None
    day_type: str | None = None
    model: str | None = None
    model_version: str | None = None
    total_spaces: int | None = None
    points: list[ForecastPoint] = []


class Weights(BaseModel):
    distance: float
    free_now: float
    price: float
    predicted: float


class ScoreComponent(BaseModel):
    value: float | None  # 0..1, higher is better; None when not available
    weight: float  # weight actually used (renormalised over available components)
    detail: str


class Recommendation(BaseModel):
    location_id: int
    name: str
    city: str
    address: str
    hourly_rate: Decimal
    distance_km: float | None
    free_spaces: int
    total_spaces: int
    predicted_rate: float | None
    score: float
    rank: int
    components: dict[str, ScoreComponent]
    missing: list[str]


class RecommendationResponse(BaseModel):
    at: datetime
    weights_requested: Weights
    formula: str
    items: list[Recommendation]
