"""Dashboard statistics (admin only). Built on the SQL views v_location_availability
and v_daily_revenue, and on the occupancy_records history."""
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Query
from sqlalchemy import func, select, text

from app.core.deps import AdminUser, DbSession
from app.models import OccupancyRecord, ParkingLocation, ParkingSpace, Reservation, ReservationStatus, User
from app.schemas.stats import ActivityItem, LocationStat, OccupancyPoint, Overview, RevenuePoint, TimelinePoint
from app.services import reservations as svc

router = APIRouter(prefix="/stats", tags=["statistics (admin)"])

# Accounts created by `python -m app.seed --sample-activity`.
SAMPLE_EMAIL_PREFIX = "demo.client"



@router.get("/overview", response_model=Overview)
def overview(_: AdminUser, db: DbSession):
    """Admin: dashboard figures — spaces by state, occupancy rate, active and upcoming reservations, users, revenue (total and last 30 days), and how many reservations are sample activity."""
    svc.refresh_statuses(db)
    a = db.execute(
        text(
            "SELECT COUNT(*) AS locations, COALESCE(SUM(total_spaces),0) AS total, COALESCE(SUM(free_spaces),0) AS free, "
            "COALESCE(SUM(occupied_spaces),0) AS occupied, COALESCE(SUM(reserved_spaces),0) AS reserved, "
            "COALESCE(SUM(out_of_service),0) AS oos "
            "FROM v_location_availability v JOIN parking_locations l ON l.id = v.location_id WHERE l.is_active"
        )
    ).mappings().one()
    today = svc.utcnow().astimezone(svc.get_settings().tz).date()
    rev = db.execute(
        text(
            # Revenue counts bookings that start today or earlier (upcoming ones are not earned yet);
            # "last 30 days" = today and the 29 days before, the same window as GET /stats/revenue.
            "SELECT COALESCE(SUM(revenue) FILTER (WHERE day <= :today),0) AS total, "
            "COALESCE(SUM(revenue) FILTER (WHERE day BETWEEN :since AND :today),0) AS last30 FROM v_daily_revenue"
        ),
        {"since": today - timedelta(days=29), "today": today},
    ).mappings().one()
    counts = dict(db.execute(select(Reservation.status, func.count()).group_by(Reservation.status)).all())
    busy = a["occupied"] + a["reserved"]
    return Overview(
        total_locations=a["locations"],
        total_spaces=a["total"],
        free_spaces=a["free"],
        occupied_spaces=a["occupied"],
        reserved_spaces=a["reserved"],
        out_of_service=a["oos"],
        occupancy_rate=round(busy / a["total"], 4) if a["total"] else 0.0,
        active_reservations=counts.get(ReservationStatus.ACTIVE, 0),
        upcoming_reservations=counts.get(ReservationStatus.CONFIRMED, 0) + counts.get(ReservationStatus.PENDING, 0),
        total_users=db.scalar(select(func.count()).select_from(User)),
        revenue_total=Decimal(rev["total"]),
        revenue_last_30_days=Decimal(rev["last30"]),
        sample_reservations=db.scalar(
            select(func.count()).select_from(Reservation).join(User, User.id == Reservation.user_id)
            .where(User.email.like(f"{SAMPLE_EMAIL_PREFIX}%"))
        ),
    )


# Hourly booked capacity, computed in SQL: one row per hour from generate_series,
# counting the non-cancelled reservations that overlap that hour.
TIMELINE_SQL = text(
    """
    WITH hours AS (
        SELECT generate_series(
                   date_trunc('hour', now()) - make_interval(hours => :past - 1),
                   date_trunc('hour', now()) + make_interval(hours => :future),
                   interval '1 hour') AS h
    ),
    capacity AS (
        SELECT COUNT(*) AS total
          FROM parking_spaces s
          JOIN parking_locations l ON l.id = s.location_id
         WHERE s.status <> 'OUT_OF_SERVICE' AND l.is_active
           AND (CAST(:loc AS integer) IS NULL OR s.location_id = :loc)
    )
    SELECT h.h AS hour,
           (SELECT COUNT(DISTINCT r.space_id)
              FROM reservations r
              JOIN parking_spaces s ON s.id = r.space_id
             WHERE r.status <> 'CANCELLED'
               AND r.start_time < h.h + interval '1 hour'
               AND r.end_time > h.h
               AND (CAST(:loc AS integer) IS NULL OR s.location_id = :loc)) AS booked,
           c.total,
           h.h > now() AS is_future
      FROM hours h CROSS JOIN capacity c
     ORDER BY h.h
    """
)


@router.get("/occupancy-timeline", response_model=list[TimelinePoint])
def occupancy_timeline(
    _: AdminUser,
    db: DbSession,
    past_hours: int = Query(default=168, ge=1, le=24 * 31),
    future_hours: int = Query(default=24, ge=0, le=24 * 7),
    location_id: int | None = None,
):
    """Share of capacity booked, hour by hour (past and upcoming), from the reservations."""
    rows = db.execute(TIMELINE_SQL, {"past": past_hours, "future": future_hours, "loc": location_id}).mappings()
    return [
        TimelinePoint(
            hour=r["hour"],
            booked_spaces=min(r["booked"], r["total"]),
            total_spaces=r["total"],
            occupancy_rate=round(min(r["booked"], r["total"]) / r["total"], 4) if r["total"] else 0.0,
            is_future=r["is_future"],
        )
        for r in rows
    ]


@router.get("/revenue", response_model=list[RevenuePoint])
def revenue(_: AdminUser, db: DbSession, days: int = Query(default=30, ge=1, le=365), location_id: int | None = None):
    """Daily revenue for the last `days` days (zero-filled, so charts have no gaps)."""
    today = svc.utcnow().astimezone(svc.get_settings().tz).date()
    start = today - timedelta(days=days - 1)
    sql = "SELECT day, SUM(revenue) AS revenue, SUM(reservations) AS n FROM v_daily_revenue WHERE day BETWEEN :s AND :e"
    params = {"s": start, "e": today}
    if location_id:
        sql += " AND location_id = :loc"
        params["loc"] = location_id
    rows = {r["day"]: r for r in db.execute(text(sql + " GROUP BY day"), params).mappings()}
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        r = rows.get(d)
        out.append(RevenuePoint(day=d, revenue=Decimal(r["revenue"]) if r else Decimal(0), reservations=int(r["n"]) if r else 0))
    return out


@router.get("/locations", response_model=list[LocationStat])
def per_location(_: AdminUser, db: DbSession):
    """Admin: availability, occupancy rate and last-30-days revenue of every car park."""
    svc.refresh_statuses(db)
    today = svc.utcnow().astimezone(svc.get_settings().tz).date()
    rows = db.execute(
        text(
            "SELECT v.*, COALESCE(r.rev, 0) AS rev FROM v_location_availability v "
            "LEFT JOIN (SELECT location_id, SUM(revenue) AS rev FROM v_daily_revenue WHERE day BETWEEN :since AND :today "
            "GROUP BY location_id) r ON r.location_id = v.location_id ORDER BY v.name"
        ),
        {"since": today - timedelta(days=29), "today": today},
    ).mappings()
    return [
        LocationStat(
            location_id=r["location_id"],
            name=r["name"],
            total_spaces=r["total_spaces"],
            free_spaces=r["free_spaces"],
            occupied_spaces=r["occupied_spaces"],
            reserved_spaces=r["reserved_spaces"],
            occupancy_rate=round((r["occupied_spaces"] + r["reserved_spaces"]) / r["total_spaces"], 4)
            if r["total_spaces"]
            else 0.0,
            revenue_last_30_days=Decimal(r["rev"]),
        )
        for r in rows
    ]


@router.get("/occupancy", response_model=list[OccupancyPoint])
def occupancy_history(
    _: AdminUser,
    db: DbSession,
    location_id: int | None = None,
    hours: int = Query(default=24, ge=1, le=24 * 90),
    source: str | None = Query(default=None, pattern="^(AI_DETECTION|RESERVATION|DATASET|MANUAL)$"),
):
    """Admin: recorded occupancy snapshots (e.g. from AI detection), oldest first, over the last `hours`; filter by car park and source."""
    since = svc.utcnow() - timedelta(hours=hours)
    stmt = select(OccupancyRecord).where(OccupancyRecord.recorded_at >= since)
    if location_id:
        stmt = stmt.where(OccupancyRecord.location_id == location_id)
    if source:
        stmt = stmt.where(OccupancyRecord.source == source)
    rows = db.scalars(stmt.order_by(OccupancyRecord.recorded_at).limit(5000)).all()
    return [
        OccupancyPoint(
            recorded_at=r.recorded_at,
            location_id=r.location_id,
            occupied_count=r.occupied_count,
            total_count=r.total_count,
            occupancy_rate=float(r.occupancy_rate),
            source=r.source.value,
        )
        for r in rows
    ]


@router.get("/activity", response_model=list[ActivityItem])
def recent_activity(_: AdminUser, db: DbSession, limit: int = Query(default=20, ge=1, le=100)):
    """Latest reservation events (creations and cancellations), newest first."""
    base = (
        select(Reservation, User.full_name, ParkingLocation.name, ParkingSpace.code)
        .join(User, User.id == Reservation.user_id)
        .join(ParkingSpace, ParkingSpace.id == Reservation.space_id)
        .join(ParkingLocation, ParkingLocation.id == ParkingSpace.location_id)
    )
    created = db.execute(base.order_by(Reservation.created_at.desc()).limit(limit)).all()
    cancelled = db.execute(
        base.where(Reservation.cancelled_at.is_not(None)).order_by(Reservation.cancelled_at.desc()).limit(limit)
    ).all()
    events = [
        ActivityItem(
            reservation_id=r.id, event="created", at=r.created_at, user_name=u, location_name=l, space_code=c,
            status=r.status.value,
        )
        for r, u, l, c in created
    ] + [
        ActivityItem(
            reservation_id=r.id, event="cancelled", at=r.cancelled_at, user_name=u, location_name=l, space_code=c,
            status=r.status.value,
        )
        for r, u, l, c in cancelled
    ]
    events.sort(key=lambda e: e.at, reverse=True)
    return events[:limit]
