"""Import every model so Base.metadata knows all tables (used by Alembic)."""
from app.models.analytics import AIPrediction, DetectionRun, OccupancyRecord
from app.models.enums import (
    DetectionMode,
    OccupancySource,
    ReservationStatus,
    SpaceStatus,
    SpaceType,
    UserRole,
    VehicleType,
)
from app.models.parking_location import ParkingLocation
from app.models.parking_space import ParkingSpace
from app.models.reservation import Reservation
from app.models.user import User
from app.models.vehicle import Vehicle

__all__ = [
    "AIPrediction",
    "DetectionMode",
    "DetectionRun",
    "OccupancyRecord",
    "OccupancySource",
    "ParkingLocation",
    "ParkingSpace",
    "Reservation",
    "ReservationStatus",
    "SpaceStatus",
    "SpaceType",
    "User",
    "UserRole",
    "Vehicle",
    "VehicleType",
]
