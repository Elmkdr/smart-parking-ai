from datetime import datetime, time
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import SpaceStatus, SpaceType
from app.schemas.common import ORMModel


# ---- locations -------------------------------------------------------------------
class LocationBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    address: str = Field(min_length=3, max_length=255)
    city: str = Field(min_length=2, max_length=80)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    hourly_rate: Decimal = Field(ge=0, le=1000, max_digits=8, decimal_places=2)
    is_24h: bool = False
    opening_time: time | None = None
    closing_time: time | None = None
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool = True


def _check_hours(is_24h: bool, opening: time | None, closing: time | None) -> None:
    if is_24h:
        return
    if opening is None or closing is None:
        raise ValueError("opening_time and closing_time are required unless is_24h is true")
    if closing <= opening:
        raise ValueError("closing_time must be after opening_time")


class LocationCreate(LocationBase):
    @model_validator(mode="after")
    def _hours(self):
        _check_hours(self.is_24h, self.opening_time, self.closing_time)
        return self


class LocationUpdate(BaseModel):
    """Partial update; the final opening-hours combination is re-checked in the route."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, min_length=3, max_length=255)
    city: str | None = Field(default=None, min_length=2, max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    hourly_rate: Decimal | None = Field(default=None, ge=0, le=1000, max_digits=8, decimal_places=2)
    is_24h: bool | None = None
    opening_time: time | None = None
    closing_time: time | None = None
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class Availability(BaseModel):
    total_spaces: int
    free_spaces: int
    occupied_spaces: int
    reserved_spaces: int
    out_of_service: int
    occupancy_rate: float


class LocationOut(ORMModel, LocationBase):
    id: int
    camera_id: str | None = None
    created_at: datetime


class LocationWithAvailability(LocationOut):
    availability: Availability
    distance_km: float | None = None
    is_open_now: bool


# ---- spaces ----------------------------------------------------------------------
Point = tuple[float, float]


def _check_polygon(v: list[Point] | None) -> list[Point] | None:
    if v is None:
        return None
    if len(v) < 3:
        raise ValueError("a polygon needs at least 3 points")
    for x, y in v:
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError("polygon coordinates must be normalised to [0, 1]")
    return v


class SpaceCreate(BaseModel):
    code: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    level: int = Field(default=0, ge=-10, le=50)
    space_type: SpaceType = SpaceType.STANDARD
    status: SpaceStatus = SpaceStatus.FREE
    polygon: list[Point] | None = None

    @field_validator("polygon")
    @classmethod
    def _poly(cls, v):
        return _check_polygon(v)


class SpaceBulkCreate(BaseModel):
    prefix: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9_-]+$")
    count: int = Field(ge=1, le=500)
    start_number: int = Field(default=1, ge=0, le=9999)
    level: int = Field(default=0, ge=-10, le=50)
    space_type: SpaceType = SpaceType.STANDARD


class SpaceUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    level: int | None = Field(default=None, ge=-10, le=50)
    space_type: SpaceType | None = None
    status: SpaceStatus | None = None
    polygon: list[Point] | None = None

    @field_validator("polygon")
    @classmethod
    def _poly(cls, v):
        return _check_polygon(v)


class SpaceOut(ORMModel):
    id: int
    location_id: int
    code: str
    level: int
    space_type: SpaceType
    status: SpaceStatus
    polygon: list[Point] | None
    status_updated_at: datetime


class SpaceWithAvailability(SpaceOut):
    # True if the space can be booked for the requested window
    is_available: bool
    # True if a reservation currently holds the space (now)
    is_reserved_now: bool
