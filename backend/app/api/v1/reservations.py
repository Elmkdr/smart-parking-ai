"""Reservations: clients book / cancel / follow theirs; admins manage all."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select

from app.core.config import get_settings
from app.core.deps import AdminUser, CurrentUser, DbSession
from app.models import ParkingSpace, Reservation, ReservationStatus, User, UserRole
from app.schemas.common import Page
from app.schemas.reservation import ReservationCreate, ReservationOut, ReservationStatusUpdate
from app.services import reservations as svc

router = APIRouter(prefix="/reservations", tags=["reservations"])


def _load(db, reservation_id: int) -> Reservation:
    r = db.get(Reservation, reservation_id, options=svc.load_options())
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Reservation not found")
    return r


def _page(db, stmt, limit: int, offset: int) -> Page[ReservationOut]:
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.options(*svc.load_options()).order_by(Reservation.start_time.desc(), Reservation.id.desc()).limit(limit).offset(offset)
    ).unique().all()
    return Page(items=[svc.to_out(r) for r in rows], total=total, limit=limit, offset=offset)


# ---- client ----------------------------------------------------------------------
@router.post("", response_model=ReservationOut, status_code=status.HTTP_201_CREATED)
def create(data: ReservationCreate, user: CurrentUser, db: DbSession):
    """Book a space for [start_time, end_time) (ISO 8601 with offset). The reservation is CONFIRMED at once and its price is fixed.

    Rules: start not in the past, at most 30 days ahead, 15 minutes to 24 hours, within one opening period of the car park (its time zone), space in service and not booked over the same period (a PostgreSQL exclusion constraint guarantees it even under concurrent requests), and the optional vehicle must be yours and free.
    """
    svc.refresh_statuses(db)
    r = svc.create_reservation(db, user, data)
    return svc.to_out(_load(db, r.id))


@router.get("/me", response_model=Page[ReservationOut])
def my_reservations(
    user: CurrentUser,
    db: DbSession,
    status_filter: ReservationStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Your reservations, newest first; optional status filter, paginated."""
    svc.refresh_statuses(db)
    stmt = select(Reservation).where(Reservation.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Reservation.status == status_filter)
    return _page(db, stmt, limit, offset)


@router.get("/me/current", response_model=ReservationOut | None)
def my_current_reservation(user: CurrentUser, db: DbSession):
    """The reservation in progress, or else the next upcoming one (null if none)."""
    svc.refresh_statuses(db)
    base = select(Reservation).options(*svc.load_options()).where(Reservation.user_id == user.id)
    r = db.scalars(base.where(Reservation.status == ReservationStatus.ACTIVE).order_by(Reservation.start_time)).first()
    if r is None:
        r = db.scalars(
            base.where(Reservation.status.in_([ReservationStatus.CONFIRMED, ReservationStatus.PENDING])).order_by(
                Reservation.start_time
            )
        ).first()
    return svc.to_out(r) if r else None


@router.get("/{reservation_id}", response_model=ReservationOut)
def get_one(reservation_id: int, user: CurrentUser, db: DbSession):
    """One reservation (yours, or any for an administrator; others get 404)."""
    svc.refresh_statuses(db)
    r = _load(db, reservation_id)
    if r.user_id != user.id and user.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Reservation not found")
    return svc.to_out(r)


@router.post("/{reservation_id}/cancel", response_model=ReservationOut)
def cancel(reservation_id: int, user: CurrentUser, db: DbSession):
    """Cancel a reservation. Clients can cancel their own until it starts (an ACTIVE one cannot be cancelled by the client); administrators can cancel any that is not finished."""
    svc.refresh_statuses(db)
    r = svc.cancel_reservation(db, user, _load(db, reservation_id))
    return svc.to_out(_load(db, r.id))


# ---- administration --------------------------------------------------------------
@router.get("", response_model=Page[ReservationOut])
def list_all(
    _: AdminUser,
    db: DbSession,
    status_filter: ReservationStatus | None = Query(default=None, alias="status"),
    location_id: int | None = None,
    user_id: int | None = None,
    q: str | None = Query(default=None, max_length=100, description="search user name / email"),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Admin: all reservations, filterable by status, car park, user, text (user name / e-mail) and start date range; paginated."""
    svc.refresh_statuses(db)
    tz = get_settings().tz
    stmt = select(Reservation).join(ParkingSpace, ParkingSpace.id == Reservation.space_id)
    if status_filter:
        stmt = stmt.where(Reservation.status == status_filter)
    if location_id:
        stmt = stmt.where(ParkingSpace.location_id == location_id)
    if user_id:
        stmt = stmt.where(Reservation.user_id == user_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.join(User, User.id == Reservation.user_id).where(or_(User.full_name.ilike(like), User.email.ilike(like)))
    if date_from:
        stmt = stmt.where(Reservation.start_time >= datetime.combine(date_from, time.min, tz))
    if date_to:
        stmt = stmt.where(Reservation.start_time < datetime.combine(date_to + timedelta(days=1), time.min, tz))
    return _page(db, stmt, limit, offset)


@router.patch("/{reservation_id}/status", response_model=ReservationOut)
def set_status(reservation_id: int, data: ReservationStatusUpdate, _: AdminUser, db: DbSession):
    """Admin: change a reservation's status by hand. Allowed: PENDING → CONFIRMED / CANCELLED; CONFIRMED → ACTIVE / COMPLETED / CANCELLED; ACTIVE → COMPLETED / CANCELLED. COMPLETED and CANCELLED are final (409)."""
    svc.refresh_statuses(db)
    r = svc.admin_set_status(db, _load(db, reservation_id), data.status)
    return svc.to_out(_load(db, r.id))
