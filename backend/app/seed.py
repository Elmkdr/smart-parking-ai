"""Seed the database with the initial administrator and sample parking locations.

    python -m app.seed                            # admin + sample locations
    python -m app.seed --sample-activity          # + sample bookings (see app/sample_activity.py)
    python -m app.seed --remove-sample-activity   # remove the sample bookings
    python -m app.seed --remove-e2e-accounts      # remove the accounts left by frontend/e2e/smoke.mjs

Idempotent: existing rows (same e-mail / location name) are left untouched.
The locations are SAMPLE DATA for demonstration (fictional car parks placed in
Monastir, Tunisia); they are labelled as such in their description.
"""
from datetime import time
from decimal import Decimal

from pydantic import ValidationError
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import ParkingLocation, ParkingSpace, Reservation, SpaceType, User, UserRole, Vehicle
from app.schemas.user import UserLogin

SAMPLE_LOCATIONS = [
    # name, address, lat, lng, rate (TND/h), 24h, open, close, spaces [(prefix, count, level, type)]
    ("Parking Centre-Ville", "Avenue Habib Bourguiba", 35.7670, 10.8262, "1.50", False, time(7), time(22),
     [("A", 30, 0, SpaceType.STANDARD), ("P", 4, 0, SpaceType.PMR), ("E", 6, 0, SpaceType.EV)]),
    ("Parking Marina", "Port de plaisance Cap Monastir", 35.7790, 10.8330, "2.50", True, None, None,
     [("M", 40, 0, SpaceType.STANDARD), ("M2", 20, 1, SpaceType.STANDARD), ("P", 4, 0, SpaceType.PMR)]),
    ("Parking Gare", "Rue de la Gare", 35.7633, 10.8210, "1.00", False, time(6), time(23),
     [("G", 26, 0, SpaceType.STANDARD), ("MO", 6, 0, SpaceType.MOTO)]),
    ("Parking Campus", "Avenue de l'Environnement", 35.7685, 10.8085, "0.80", False, time(7, 30), time(19),
     [("C", 45, 0, SpaceType.STANDARD), ("P", 3, 0, SpaceType.PMR), ("E", 2, 0, SpaceType.EV)]),
]


def seed() -> None:
    s = get_settings()
    with SessionLocal() as db:
        try:
            # Same validation as the login endpoint, so the admin can always log in.
            UserLogin(email=s.admin_email, password="x")
            email_ok = True
        except ValidationError as exc:
            email_ok = False
            print(f"ADMIN_EMAIL is not a valid login e-mail ({exc.errors()[0]['msg']}): administrator not created")
        if not email_ok:
            pass
        elif not s.admin_password or s.admin_password == "CHANGE_ME":
            print("ADMIN_PASSWORD is not set in .env: administrator not created")
        elif db.scalar(select(User).where(User.email == s.admin_email.lower())):
            print(f"administrator {s.admin_email}: already exists")
        else:
            db.add(
                User(
                    email=s.admin_email.lower(),
                    password_hash=hash_password(s.admin_password),
                    full_name="Platform Administrator",
                    role=UserRole.ADMIN,
                )
            )
            print(f"administrator {s.admin_email}: created")

        for name, address, lat, lng, rate, is_24h, opening, closing, groups in SAMPLE_LOCATIONS:
            if db.scalar(select(ParkingLocation).where(ParkingLocation.name == name)):
                print(f"location {name}: already exists")
                continue
            loc = ParkingLocation(
                name=name,
                description="Sample location (demo data) for the Smart Parking AI prototype.",
                address=address,
                city="Monastir",
                latitude=lat,
                longitude=lng,
                hourly_rate=Decimal(rate),
                is_24h=is_24h,
                opening_time=opening,
                closing_time=closing,
            )
            for prefix, count, level, space_type in groups:
                for n in range(1, count + 1):
                    loc.spaces.append(
                        ParkingSpace(code=f"{prefix}-{n:02d}", level=level, space_type=space_type)
                    )
            db.add(loc)
            print(f"location {name}: created with {len(loc.spaces)} spaces")
        db.commit()


E2E_EMAIL_LIKE = "e2e.%@example.com"  # accounts registered by frontend/e2e/smoke.mjs


def remove_e2e_accounts(db) -> dict[str, int]:
    """Delete the throw-away end-to-end test accounts with their reservations and vehicles."""
    ids = list(db.scalars(select(User.id).where(User.email.like(E2E_EMAIL_LIKE))))
    counts = {"accounts": len(ids), "reservations": 0, "vehicles": 0}
    if ids:
        counts["reservations"] = db.execute(delete(Reservation).where(Reservation.user_id.in_(ids))).rowcount
        counts["vehicles"] = db.execute(delete(Vehicle).where(Vehicle.user_id.in_(ids))).rowcount
        db.execute(delete(User).where(User.id.in_(ids)))
        db.commit()
    return counts


if __name__ == "__main__":
    import argparse

    from app import sample_activity

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--sample-activity", action="store_true", help="also generate sample bookings")
    group.add_argument("--remove-sample-activity", action="store_true", help="remove the sample bookings")
    group.add_argument("--remove-e2e-accounts", action="store_true",
                       help=f"remove the end-to-end test accounts ({E2E_EMAIL_LIKE})")
    args = parser.parse_args()
    if args.remove_e2e_accounts:
        with SessionLocal() as session:
            c = remove_e2e_accounts(session)
            print(f"removed {c['accounts']} e2e accounts, {c['reservations']} reservations, {c['vehicles']} vehicles")
    elif args.remove_sample_activity:
        with SessionLocal() as session:
            sample_activity.remove_sample_activity(session)
    else:
        seed()
        if args.sample_activity:
            with SessionLocal() as session:
                sample_activity.add_sample_activity(session)
