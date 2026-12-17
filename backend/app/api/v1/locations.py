"""Parking locations (public read, admin write) and their spaces."""
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import AdminUser, DbSession
from app.models import ParkingLocation, ParkingSpace, Reservation
from app.schemas.parking import (
    LocationCreate,
    LocationOut,
    LocationUpdate,
    LocationWithAvailability,
    SpaceBulkCreate,
    SpaceCreate,
    SpaceOut,
    SpaceWithAvailability,
    _check_hours,
)
from app.schemas.reservation import PriceQuote
from app.services import reservations as reservation_service
from app.services.availability import (
    empty_availability,
    haversine_km,
    is_open_at,
    location_availability,
    spaces_with_availability,
)

router = APIRouter(prefix="/locations", tags=["parking locations"])


def _get_location(db, location_id: int, include_inactive: bool = True) -> ParkingLocation:
    loc = db.get(ParkingLocation, location_id)
    if loc is None or (not include_inactive and not loc.is_active):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Parking location not found")
    return loc


def _enrich(db, locations: list[ParkingLocation], lat: float | None, lng: float | None) -> list[dict]:
    avail = location_availability(db, [loc.id for loc in locations])
    now = reservation_service.utcnow()
    out = []
    for loc in locations:
        item = LocationOut.model_validate(loc).model_dump()
        item["availability"] = avail.get(loc.id, empty_availability())
        item["distance_km"] = (
            round(haversine_km(lat, lng, loc.latitude, loc.longitude), 2) if lat is not None and lng is not None else None
        )
        item["is_open_now"] = loc.is_active and is_open_at(loc, now)
        out.append(item)
    return out


@router.get("", response_model=list[LocationWithAvailability])
def list_locations(
    db: DbSession,
    q: str | None = Query(default=None, max_length=100, description="search in name, address, city"),
    city: str | None = Query(default=None, max_length=80),
    lat: float | None = Query(default=None, ge=-90, le=90, description="user position, to sort by distance"),
    lng: float | None = Query(default=None, ge=-180, le=180),
    max_distance_km: float | None = Query(default=None, gt=0, le=500),
    only_available: bool = False,
    include_inactive: bool = Query(default=False, description="admin screens: also list inactive locations"),
):
    """Public: car parks with live availability (free / occupied / reserved / out of service) and whether they are open now.

    Search by text or city; with `lat`/`lng` the list is sorted by distance and each item has `distance_km` (optionally limited by `max_distance_km`).
    """
    reservation_service.refresh_statuses(db)
    stmt = select(ParkingLocation)
    if not include_inactive:
        stmt = stmt.where(ParkingLocation.is_active.is_(True))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(ParkingLocation.name.ilike(like), ParkingLocation.address.ilike(like), ParkingLocation.city.ilike(like))
        )
    if city:
        stmt = stmt.where(ParkingLocation.city.ilike(city.strip()))
    items = _enrich(db, list(db.scalars(stmt.order_by(ParkingLocation.name))), lat, lng)
    if only_available:
        items = [i for i in items if i["availability"].free_spaces > 0]
    if lat is not None and lng is not None:
        if max_distance_km:
            items = [i for i in items if i["distance_km"] <= max_distance_km]
        items.sort(key=lambda i: i["distance_km"])
    return items


@router.get("/{location_id}", response_model=LocationWithAvailability)
def get_location(location_id: int, db: DbSession, lat: float | None = None, lng: float | None = None):
    """Public: one car park with live availability (and distance when `lat`/`lng` are given)."""
    reservation_service.refresh_statuses(db)
    return _enrich(db, [_get_location(db, location_id)], lat, lng)[0]


@router.get("/{location_id}/spaces", response_model=list[SpaceWithAvailability])
def list_location_spaces(
    location_id: int,
    db: DbSession,
    start: AwareDatetime | None = Query(default=None, description="window start (ISO 8601 with offset)"),
    end: AwareDatetime | None = None,
):
    """All spaces of a location, flagged available or not for [start, end) (default: next hour)."""
    _get_location(db, location_id)
    reservation_service.refresh_statuses(db)
    now = reservation_service.utcnow()
    start = start or now
    end = end or start + timedelta(hours=1)
    if end <= start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end must be after start")
    rows = spaces_with_availability(db, location_id, start, end, now)
    return [
        SpaceWithAvailability(
            **SpaceOut.model_validate(r["space"]).model_dump(),
            is_available=r["is_available"],
            is_reserved_now=r["is_reserved_now"],
        )
        for r in rows
    ]


@router.get("/{location_id}/quote", response_model=PriceQuote)
def price_quote(location_id: int, start: AwareDatetime, end: AwareDatetime, db: DbSession):
    """Public: price of a stay. Every started hour is billed at the car park's hourly rate (minimum one hour)."""
    if end <= start:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end must be after start")
    return reservation_service.quote(_get_location(db, location_id), start, end)


# ---- administration --------------------------------------------------------------
@router.post("", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
def create_location(data: LocationCreate, _: AdminUser, db: DbSession):
    """Admin: create a car park (name unique; opening hours required unless `is_24h`)."""
    loc = ParkingLocation(**data.model_dump())
    if loc.is_24h:
        loc.opening_time = loc.closing_time = None
    db.add(loc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="A parking location with this name already exists") from None
    db.refresh(loc)
    return loc


@router.patch("/{location_id}", response_model=LocationOut)
def update_location(location_id: int, data: LocationUpdate, _: AdminUser, db: DbSession):
    """Admin: update a car park; `is_active: false` hides it from clients."""
    loc = _get_location(db, location_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(loc, field, value)
    if loc.is_24h:
        loc.opening_time = loc.closing_time = None
    try:
        _check_hours(loc.is_24h, loc.opening_time, loc.closing_time)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="A parking location with this name already exists") from None
    db.refresh(loc)
    return loc


@router.delete("/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(location_id: int, _: AdminUser, db: DbSession) -> None:
    """Admin: delete a car park and its spaces. Refused (409) if any of its spaces has reservations: deactivate it instead."""
    loc = _get_location(db, location_id)
    has_reservations = db.scalar(
        select(func.count())
        .select_from(Reservation)
        .join(ParkingSpace, ParkingSpace.id == Reservation.space_id)
        .where(ParkingSpace.location_id == loc.id)
    )
    if has_reservations:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This location has reservations and cannot be deleted; deactivate it instead",
        )
    db.delete(loc)
    db.commit()


@router.post("/{location_id}/spaces", response_model=SpaceOut, status_code=status.HTTP_201_CREATED)
def create_space(location_id: int, data: SpaceCreate, _: AdminUser, db: DbSession):
    """Admin: add one space to a car park (code unique within the car park)."""
    _get_location(db, location_id)
    space = ParkingSpace(location_id=location_id, **data.model_dump())
    db.add(space)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Space code '{data.code}' already exists here") from None
    db.refresh(space)
    return space


@router.post("/{location_id}/spaces/bulk", response_model=list[SpaceOut], status_code=status.HTTP_201_CREATED)
def create_spaces_bulk(location_id: int, data: SpaceBulkCreate, _: AdminUser, db: DbSession):
    """Admin: create `count` spaces in one call, coded PREFIX-NN from `start_number` (e.g. A-01 … A-40). 409 if a code already exists."""
    _get_location(db, location_id)
    width = max(2, len(str(data.start_number + data.count - 1)))
    spaces = [
        ParkingSpace(
            location_id=location_id,
            code=f"{data.prefix}-{n:0{width}d}",
            level=data.level,
            space_type=data.space_type,
        )
        for n in range(data.start_number, data.start_number + data.count)
    ]
    db.add_all(spaces)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Some of these space codes already exist") from None
    for s in spaces:
        db.refresh(s)
    return spaces
