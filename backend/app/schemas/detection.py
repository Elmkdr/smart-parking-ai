from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models import DetectionMode
from app.schemas.common import ORMModel


class AIStatus(BaseModel):
    available: bool
    error: str | None = None
    info: dict | None = None


class CameraOut(BaseModel):
    camera_id: str
    name: str
    site: str
    dataset: str
    spaces: int
    location_id: int | None = None
    location_name: str | None = None


class CameraLocationCreate(BaseModel):
    """Create a parking location whose spaces come from a camera layout."""
    name: str | None = Field(default=None, min_length=2, max_length=120)
    hourly_rate: Decimal = Field(default=Decimal("2.00"), ge=0, le=1000, max_digits=8, decimal_places=2)
    is_active: bool = True


class SampleOut(BaseModel):
    id: str
    camera_id: str
    file: str
    weather: str
    taken_at: str


class DetectionRunSummary(ORMModel):
    id: int
    location_id: int | None
    location_name: str | None = None
    mode: DetectionMode
    method: str
    model_name: str
    model_version: str | None
    total_spaces: int
    occupied_count: int
    free_count: int
    occupancy_rate: float
    inference_ms: float | None
    created_at: datetime
    source_kind: str | None = None
    applied_to_spaces: bool = False
    agreement: dict | None = None


class DetectionRunOut(DetectionRunSummary):
    results: dict | None
    created_by: int | None
