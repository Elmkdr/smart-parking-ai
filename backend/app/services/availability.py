"""Availability computations, backed by the v_location_availability view."""
import math
from datetime import datetime

from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ParkingLocation, ParkingSpace, Reservation, SpaceStatus
from app.models.enums import BLOCKING_STATUSES
from app.schemas.parking import Availability


def location_availability(db: Session, location_ids: list[int] | None = None) -> dict[int, Availability]:
    query = "SELECT * FROM v_location_availability"
    params = {}
    if location_ids is not None:
        if not location_ids:
            return {}
        query += " WHERE location_id = ANY(:ids)"
        params["ids"] = location_ids
    result = {}
    for row in db.execute(text(query), params).mappings():
        total = row["total_spaces"]
        busy = row["occupied_spaces"] + row["reserved_spaces"]
        result[row["location_id"]] = Availability(
            total_spaces=total,
            free_spaces=row["free_spaces"],
            occupied_spaces=row["occupied_spaces"],
            reserved_spaces=row["reserved_spaces"],
            out_of_service=row["out_of_service"],
            occupancy_rate=round(busy / total, 4) if total else 0.0,
        )
    return result


def empty_availability() -> Availability:
    return Availability(
        total_spaces=0, free_spaces=0, occupied_spaces=0, reserved_spaces=0, out_of_service=0, occupancy_rate=0.0
    )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def is_open_at(location: ParkingLocation, moment: datetime) -> bool:
    if location.is_24h:
        return True
    local = moment.astimezone(get_settings().tz).time()
    return location.opening_time <= local < location.closing_time


def overlapping_reservation_exists(start: datetime, end: datetime):
    """SQL EXISTS clause: a blocking reservation of ParkingSpace overlaps [start, end)."""
    return exists().where(
        Reservation.space_id == ParkingSpace.id,
        Reservation.status.in_(BLOCKING_STATUSES),
        Reservation.start_time < end,
        Reservation.end_time > start,
    )


def spaces_with_availability(
    db: Session, location_id: int, start: datetime, end: datetime, now: datetime
) -> list[dict]:
    """Every space of a location, flagged available or not for the window [start, end)."""
    window_busy = overlapping_reservation_exists(start, end).label("window_busy")
    reserved_now = (
        exists()
        .where(
            Reservation.space_id == ParkingSpace.id,
            Reservation.status.in_(BLOCKING_STATUSES),
            Reservation.start_time <= now,
            Reservation.end_time > now,
        )
        .label("reserved_now")
    )
    window_includes_now = start <= now < end
    rows = db.execute(
        select(ParkingSpace, window_busy, reserved_now)
        .where(ParkingSpace.location_id == location_id)
        .order_by(ParkingSpace.level, ParkingSpace.code)
    ).all()
    out = []
    for space, busy, res_now in rows:
        available = (
            space.status != SpaceStatus.OUT_OF_SERVICE
            and not busy
            and not (window_includes_now and space.status == SpaceStatus.OCCUPIED)
        )
        out.append({"space": space, "is_available": available, "is_reserved_now": bool(res_now)})
    return out
