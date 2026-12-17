from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class Overview(BaseModel):
    total_locations: int
    total_spaces: int
    free_spaces: int
    occupied_spaces: int
    reserved_spaces: int
    out_of_service: int
    occupancy_rate: float
    active_reservations: int
    upcoming_reservations: int
    total_users: int
    revenue_total: Decimal
    revenue_last_30_days: Decimal
    # Reservations created by `python -m app.seed --sample-activity` (demo accounts).
    # The dashboard shows a banner whenever this is > 0.
    sample_reservations: int = 0


class TimelinePoint(BaseModel):
    """Booked share of capacity during one hour, derived from reservations."""

    hour: datetime
    booked_spaces: int
    total_spaces: int
    occupancy_rate: float
    is_future: bool


class RevenuePoint(BaseModel):
    day: date
    revenue: Decimal
    reservations: int


class LocationStat(BaseModel):
    location_id: int
    name: str
    total_spaces: int
    free_spaces: int
    occupied_spaces: int
    reserved_spaces: int
    occupancy_rate: float
    revenue_last_30_days: Decimal


class OccupancyPoint(BaseModel):
    recorded_at: datetime
    location_id: int
    occupied_count: int
    total_count: int
    occupancy_rate: float
    source: str


class ActivityItem(BaseModel):
    reservation_id: int
    event: str  # created | cancelled
    at: datetime
    user_name: str
    location_name: str
    space_code: str
    status: str
