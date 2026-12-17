"""Optional SAMPLE booking activity, so the administration dashboard can be
demonstrated before real users exist.

    python -m app.seed --sample-activity          # add (idempotent)
    python -m app.seed --remove-sample-activity   # remove everything it added

What it creates, and how to recognise it:
  * 15 demo client accounts  demo.clientNN@example.com  ("Demo Client NN"), whose
    passwords are random and never stored or shown: nobody can log in with them;
  * one vehicle each (plates "DEMO NNNN");
  * reservations over the last 30 days and the next 3 days on the sample
    locations, with a plausible daily rhythm (morning / lunch / evening peaks,
    quieter weekends). Generated with a fixed random seed (reproducible).

These are NOT observations. The dashboard shows a "sample activity" banner as
long as such reservations exist (see Overview.sample_reservations), and the AI
forecasting model must never be trained on them.
"""
import math
import random
import secrets
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import ParkingLocation, Reservation, ReservationStatus, SpaceStatus, User, UserRole, Vehicle, VehicleType
from app.models.enums import BLOCKING_STATUSES

EMAIL_PREFIX = "demo.client"  # keep in sync with app.api.v1.stats.SAMPLE_EMAIL_PREFIX
N_CLIENTS = 15
DAYS_BACK = 30
DAYS_AHEAD = 3
SEED = 42

# Relative demand per local hour (peaks around 8-9h, 12-13h and 17-18h).
HOUR_WEIGHT = {h: w for h, w in zip(range(24), [
    0.1, 0.05, 0.05, 0.05, 0.05, 0.1, 0.4, 1.0, 1.6, 1.4, 1.0, 1.0,
    1.4, 1.3, 1.0, 0.9, 1.1, 1.5, 1.4, 1.0, 0.7, 0.5, 0.3, 0.2,
])}
DURATIONS_H = [1, 1, 1, 2, 2, 2, 3, 4, 6]


def _sample_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.email.like(f"{EMAIL_PREFIX}%"))))


def add_sample_activity(db: Session) -> None:
    if _sample_users(db):
        print("sample activity: already present (use --remove-sample-activity first to regenerate)")
        return
    rng = random.Random(SEED)
    tz = get_settings().tz
    now = datetime.now(UTC)

    users = []
    for i in range(1, N_CLIENTS + 1):
        u = User(
            email=f"{EMAIL_PREFIX}{i:02d}@example.com",
            # random secret, discarded: these accounts cannot be logged into
            password_hash=hash_password(secrets.token_urlsafe(24)),
            full_name=f"Demo Client {i:02d}",
            role=UserRole.CLIENT,
        )
        u.vehicles.append(Vehicle(plate_number=f"DEMO {i:04d}", brand="Sample", vehicle_type=VehicleType.CAR))
        users.append(u)
    db.add_all(users)
    db.flush()

    locations = db.scalars(
        select(ParkingLocation).where(ParkingLocation.is_active).options(selectinload(ParkingLocation.spaces))
    ).all()

    # Intervals already held per space (existing real reservations are respected).
    busy: dict[int, list[tuple[datetime, datetime]]] = defaultdict(list)
    for r in db.scalars(select(Reservation).where(Reservation.status.in_(BLOCKING_STATUSES))):
        busy[r.space_id].append((r.start_time, r.end_time))

    def free(space_id, s, e):
        return all(e <= bs or s >= be for bs, be in busy[space_id])

    rows = []
    today = now.astimezone(tz).date()
    for offset in range(-DAYS_BACK, DAYS_AHEAD + 1):
        day = today + timedelta(days=offset)
        weekend = day.weekday() >= 5
        for loc in locations:
            spaces = [s for s in loc.spaces if s.status != SpaceStatus.OUT_OF_SERVICE]
            if not spaces:
                continue
            open_h = 0 if loc.is_24h else loc.opening_time.hour
            close_h = 24 if loc.is_24h else loc.closing_time.hour
            hours = list(range(open_h, close_h))
            weights = [HOUR_WEIGHT[h] for h in hours]
            # bookings per day ~ 35-70% of capacity, fewer at weekends, fewer far ahead
            n = round(len(spaces) * rng.uniform(0.35, 0.7) * (0.55 if weekend else 1.0) * (0.6 if offset > 0 else 1.0))
            for _ in range(n):
                h = rng.choices(hours, weights)[0]
                start_local = datetime.combine(day, time(h, rng.choice([0, 15, 30, 45])), tz)
                dur = rng.choice(DURATIONS_H)
                end_local = start_local + timedelta(hours=dur)
                # a booking at a non-24h car park must end by closing time, on the same day
                if not loc.is_24h and (end_local.date() != day or end_local.time() > loc.closing_time):
                    end_local = datetime.combine(day, loc.closing_time, tz)
                start, end = start_local.astimezone(UTC), end_local.astimezone(UTC)
                if end - start < timedelta(minutes=30):
                    continue
                user = rng.choice(users)
                cancelled = rng.random() < (0.10 if end <= now else 0.05)
                created = min(now - timedelta(minutes=1), start - timedelta(hours=rng.uniform(0.5, 72)))
                space = next((s for s in rng.sample(spaces, min(12, len(spaces))) if cancelled or free(s.id, start, end)), None)
                if space is None:
                    continue  # this hour is full
                if cancelled:
                    status = ReservationStatus.CANCELLED
                    cancelled_at = min(now, created + (start - created) * rng.uniform(0.1, 0.9))
                else:
                    busy[space.id].append((start, end))
                    cancelled_at = None
                    status = (
                        ReservationStatus.COMPLETED if end <= now
                        else ReservationStatus.ACTIVE if start <= now
                        else ReservationStatus.CONFIRMED
                    )
                billed = max(1, math.ceil((end - start).total_seconds() / 3600 - 1e-9))
                rows.append(
                    Reservation(
                        user_id=user.id,
                        space_id=space.id,
                        vehicle_id=user.vehicles[0].id,
                        start_time=start,
                        end_time=end,
                        status=status,
                        total_price=(loc.hourly_rate * billed).quantize(Decimal("0.01")),
                        created_at=created,
                        cancelled_at=cancelled_at,
                    )
                )

    # The occupancy-snapshot trigger records "now" for every insert, which is
    # meaningless for back-dated sample rows: switch it off for this transaction only.
    db.execute(text("ALTER TABLE reservations DISABLE TRIGGER trg_reservations_occupancy_snapshot"))
    db.add_all(rows)
    db.flush()
    db.execute(text("ALTER TABLE reservations ENABLE TRIGGER trg_reservations_occupancy_snapshot"))
    db.commit()
    by_status = defaultdict(int)
    for r in rows:
        by_status[r.status.value] += 1
    print(f"sample activity: {len(users)} demo clients, {len(rows)} reservations {dict(by_status)}")


def remove_sample_activity(db: Session) -> None:
    users = _sample_users(db)
    ids = [u.id for u in users]
    if not ids:
        print("sample activity: nothing to remove")
        return
    n_res = db.execute(delete(Reservation).where(Reservation.user_id.in_(ids))).rowcount
    for u in users:
        db.delete(u)  # vehicles cascade
    db.commit()
    print(f"sample activity removed: {len(ids)} demo clients, {n_res} reservations")
