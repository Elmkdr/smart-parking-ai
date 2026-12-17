from datetime import datetime
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, model_validator

from app.models.enums import ReservationStatus, SpaceType
from app.schemas.common import ORMModel


class ReservationCreate(BaseModel):
    space_id: int
    vehicle_id: int | None = None
    # Time-zone-aware timestamps are required (ISO 8601 with offset, e.g. ...Z).
    start_time: AwareDatetime
    end_time: AwareDatetime

    @model_validator(mode="after")
    def _order(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class ReservationStatusUpdate(BaseModel):
    status: ReservationStatus


class ReservationLocationInfo(ORMModel):
    id: int
    name: str
    address: str
    city: str
    latitude: float
    longitude: float


class ReservationSpaceInfo(ORMModel):
    id: int
    code: str
    level: int
    space_type: SpaceType


class ReservationOut(ORMModel):
    id: int
    user_id: int
    space_id: int
    vehicle_id: int | None
    start_time: datetime
    end_time: datetime
    status: ReservationStatus
    total_price: Decimal
    created_at: datetime
    cancelled_at: datetime | None
    space: ReservationSpaceInfo
    location: ReservationLocationInfo
    vehicle_plate: str | None = None
    user_email: str | None = None
    user_name: str | None = None


class PriceQuote(BaseModel):
    hours: float
    billed_hours: int
    hourly_rate: Decimal
    total_price: Decimal
