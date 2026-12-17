"""Reservation business rules: pricing, validation, creation, cancellation, life cycle."""
import math
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models import (
    ParkingLocation,
    ParkingSpace,
    Reservation,
    ReservationStatus,
    SpaceStatus,
    User,
    UserRole,
    Vehicle,
)
from app.models.enums import BLOCKING_STATUSES
from app.schemas.reservation import PriceQuote, ReservationCreate
from app.services.errors import BusinessRuleViolation, Conflict, Forbidden, NotFound

# Requests may start slightly in the past (clock skew, form filled a minute ago).
START_GRACE = timedelta(minutes=5)

# Transitions an administrator may apply by hand. COMPLETED and CANCELLED are final.
ALLOWED_TRANSITIONS: dict[ReservationStatus, set[ReservationStatus]] = {
    ReservationStatus.PENDING: {ReservationStatus.CONFIRMED, ReservationStatus.CANCELLED},
    ReservationStatus.CONFIRMED: {ReservationStatus.ACTIVE, ReservationStatus.COMPLETED, ReservationStatus.CANCELLED},
    ReservationStatus.ACTIVE: {ReservationStatus.COMPLETED, ReservationStatus.CANCELLED},
    ReservationStatus.COMPLETED: set(),
    ReservationStatus.CANCELLED: set(),
}


def utcnow() -> datetime:
    return datetime.now(UTC)


def refresh_statuses(db: Session) -> None:
    """Advance CONFIRMED -> ACTIVE -> COMPLETED according to the clock (SQL function)."""
    db.execute(text("SELECT fn_refresh_reservation_statuses()"))
    db.commit()


def quote(location: ParkingLocation, start: datetime, end: datetime) -> PriceQuote:
    """Every started hour is billed (minimum one hour)."""
    hours = (end - start).total_seconds() / 3600
    billed = max(1, math.ceil(round(hours, 6)))
    total = (location.hourly_rate * billed).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return PriceQuote(hours=round(hours, 2), billed_hours=billed, hourly_rate=location.hourly_rate, total_price=total)


def _check_window(location: ParkingLocation, start: datetime, end: datetime, now: datetime) -> None:
    s = get_settings()
    if start < now - START_GRACE:
        raise BusinessRuleViolation("start_time is in the past")
    if start > now + timedelta(days=s.max_advance_booking_days):
        raise BusinessRuleViolation(f"reservations can be made at most {s.max_advance_booking_days} days ahead")
    if end - start > timedelta(hours=s.max_reservation_hours):
        raise BusinessRuleViolation(f"a reservation cannot exceed {s.max_reservation_hours} hours")
    if end - start < timedelta(minutes=15):
        raise BusinessRuleViolation("a reservation must last at least 15 minutes")
    if not location.is_24h:
        tz = s.tz
        ls, le = start.astimezone(tz), end.astimezone(tz)
        same_day = ls.date() == le.date()
        if not same_day or ls.time() < location.opening_time or le.time() > location.closing_time:
            raise BusinessRuleViolation(
                f"this parking is open from {location.opening_time:%H:%M} to {location.closing_time:%H:%M} "
                f"({s.app_timezone}); the reservation must fit within one opening period"
            )


def create_reservation(db: Session, user: User, data: ReservationCreate) -> Reservation:
    now = utcnow()
    start, end = data.start_time.astimezone(UTC), data.end_time.astimezone(UTC)

    space = db.get(ParkingSpace, data.space_id, options=[joinedload(ParkingSpace.location)])
    if space is None:
        raise NotFound("parking space not found")
    location = space.location
    if not location.is_active:
        raise BusinessRuleViolation("this parking location is currently closed")
    if space.status == SpaceStatus.OUT_OF_SERVICE:
        raise BusinessRuleViolation("this parking space is out of service")
    if space.status == SpaceStatus.OCCUPIED and start <= now + timedelta(minutes=15):
        raise Conflict("this parking space is occupied right now")
    _check_window(location, start, end, now)

    vehicle_id = None
    if data.vehicle_id is not None:
        vehicle = db.get(Vehicle, data.vehicle_id)
        if vehicle is None or vehicle.user_id != user.id:
            raise NotFound("vehicle not found")
        vehicle_id = vehicle.id
        # The same vehicle cannot be in two places at once.
        clash = db.scalar(
            select(Reservation.id).where(
                Reservation.vehicle_id == vehicle_id,
                Reservation.status.in_(BLOCKING_STATUSES),
                Reservation.start_time < end,
                Reservation.end_time > start,
            )
        )
        if clash:
            raise Conflict("this vehicle already has a reservation during that period")

    reservation = Reservation(
        user_id=user.id,
        space_id=space.id,
        vehicle_id=vehicle_id,
        start_time=start,
        end_time=end,
        status=ReservationStatus.CONFIRMED,
        total_price=quote(location, start, end).total_price,
    )
    db.add(reservation)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # The exclusion constraint is the final arbiter under concurrency.
        if "excl_reservations_no_overlap" in str(exc.orig):
            raise Conflict("this parking space is already reserved during that period") from None
        raise
    db.refresh(reservation)
    return reservation


def cancel_reservation(db: Session, actor: User, reservation: Reservation) -> Reservation:
    is_admin = actor.role == UserRole.ADMIN
    if reservation.user_id != actor.id and not is_admin:
        raise NotFound("reservation not found")  # do not reveal other users' reservations
    if reservation.status in (ReservationStatus.CANCELLED, ReservationStatus.COMPLETED):
        raise Conflict(f"a {reservation.status.value.lower()} reservation cannot be cancelled")
    if not is_admin and reservation.status == ReservationStatus.ACTIVE:
        raise Forbidden("a reservation that has already started cannot be cancelled; contact the operator")
    reservation.status = ReservationStatus.CANCELLED
    reservation.cancelled_at = utcnow()
    db.commit()
    db.refresh(reservation)
    return reservation


def admin_set_status(db: Session, reservation: Reservation, new_status: ReservationStatus) -> Reservation:
    if new_status == reservation.status:
        return reservation
    if new_status not in ALLOWED_TRANSITIONS[reservation.status]:
        raise Conflict(f"cannot change a reservation from {reservation.status.value} to {new_status.value}")
    reservation.status = new_status
    reservation.cancelled_at = utcnow() if new_status == ReservationStatus.CANCELLED else None
    db.commit()
    db.refresh(reservation)
    return reservation


def load_options():
    return (
        joinedload(Reservation.space).joinedload(ParkingSpace.location),
        joinedload(Reservation.vehicle),
        joinedload(Reservation.user),
    )


def to_out(r: Reservation) -> dict:
    """Flatten a reservation with its space, location, vehicle and user for the API."""
    return {
        "id": r.id,
        "user_id": r.user_id,
        "space_id": r.space_id,
        "vehicle_id": r.vehicle_id,
        "start_time": r.start_time,
        "end_time": r.end_time,
        "status": r.status,
        "total_price": r.total_price,
        "created_at": r.created_at,
        "cancelled_at": r.cancelled_at,
        "space": r.space,
        "location": r.space.location,
        "vehicle_plate": r.vehicle.plate_number if r.vehicle else None,
        "user_email": r.user.email if r.user else None,
        "user_name": r.user.full_name if r.user else None,
    }
