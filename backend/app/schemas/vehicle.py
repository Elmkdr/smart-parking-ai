import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import VehicleType
from app.schemas.common import ORMModel

PLATE_RE = re.compile(r"^[A-Z0-9][A-Z0-9 -]{1,18}[A-Z0-9]$")


def normalise_plate(v: str) -> str:
    v = " ".join(v.upper().split())
    if not PLATE_RE.match(v):
        raise ValueError("plate number must be 3-20 letters, digits, spaces or dashes")
    return v


class VehicleCreate(BaseModel):
    plate_number: str
    brand: str | None = Field(default=None, max_length=50)
    model: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=30)
    vehicle_type: VehicleType = VehicleType.CAR

    @field_validator("plate_number")
    @classmethod
    def _plate(cls, v: str) -> str:
        return normalise_plate(v)


class VehicleUpdate(BaseModel):
    plate_number: str | None = None
    brand: str | None = Field(default=None, max_length=50)
    model: str | None = Field(default=None, max_length=50)
    color: str | None = Field(default=None, max_length=30)
    vehicle_type: VehicleType | None = None

    @field_validator("plate_number")
    @classmethod
    def _plate(cls, v: str | None) -> str | None:
        return normalise_plate(v) if v is not None else None


class VehicleOut(ORMModel):
    id: int
    plate_number: str
    brand: str | None
    model: str | None
    color: str | None
    vehicle_type: VehicleType
    created_at: datetime
