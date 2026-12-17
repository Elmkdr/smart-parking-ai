"""Database-level guarantees, tested with raw SQL (independently of the API):
constraints, exclusion constraint, triggers, views, life-cycle function."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import make_user


@pytest.fixture
def ids(db):
    user = make_user("sql@example.com")
    loc = db.execute(
        text(
            "INSERT INTO parking_locations (name, address, city, latitude, longitude, hourly_rate, is_24h) "
            "VALUES ('SQL Lot', 'x street', 'Monastir', 35.7, 10.8, 2, true) RETURNING id"
        )
    ).scalar()
    spaces = [
        db.execute(text("INSERT INTO parking_spaces (location_id, code) VALUES (:l, :c) RETURNING id"), {"l": loc, "c": c}).scalar()
        for c in ("Q-1", "Q-2")
    ]
    db.commit()
    return {"user": user.id, "loc": loc, "spaces": spaces}


def insert_reservation(db, ids, space, start, end, status="CONFIRMED"):
    db.execute(
        text(
            "INSERT INTO reservations (user_id, space_id, start_time, end_time, status, total_price, cancelled_at) "
            f"VALUES (:u, :s, now() + interval '{start}', now() + interval '{end}', '{status}', 1, "
            + ("now()" if status == "CANCELLED" else "NULL")
            + ")"
        ),
        {"u": ids["user"], "s": space},
    )
    db.commit()


def expect_integrity_error(db, sql, params=None, constraint=None):
    with pytest.raises(IntegrityError) as exc:
        db.execute(text(sql), params or {})
        db.commit()
    db.rollback()
    if constraint:
        assert constraint in str(exc.value.orig)


def test_exclusion_constraint_blocks_overlap(db, ids):
    s = ids["spaces"][0]
    insert_reservation(db, ids, s, "1 hour", "3 hours")
    with pytest.raises(IntegrityError) as exc:
        insert_reservation(db, ids, s, "2 hours", "4 hours")
    db.rollback()
    assert "excl_reservations_no_overlap" in str(exc.value.orig)
    # cancelled reservations do not block (partial constraint: WHERE status IN ...)
    insert_reservation(db, ids, s, "5 hours", "6 hours", status="CANCELLED")
    insert_reservation(db, ids, s, "5 hours", "6 hours")


def test_check_constraints(db, ids):
    s = ids["spaces"][0]
    expect_integrity_error(
        db,
        "INSERT INTO reservations (user_id, space_id, start_time, end_time, total_price) VALUES (:u, :s, now(), now() - interval '1 hour', 1)",
        {"u": ids["user"], "s": s},
        "ck_reservations_time_order",
    )
    expect_integrity_error(
        db,
        "INSERT INTO reservations (user_id, space_id, start_time, end_time, status, total_price) VALUES (:u, :s, now(), now() + interval '1 hour', 'CANCELLED', 1)",
        {"u": ids["user"], "s": s},
        "ck_reservations_cancelled_at_consistent",
    )
    expect_integrity_error(db, "UPDATE parking_locations SET hourly_rate = -1", constraint="ck_parking_locations_hourly_rate_positive")
    expect_integrity_error(
        db, "UPDATE parking_locations SET is_24h = false", constraint="ck_parking_locations_opening_hours_valid"
    )
    expect_integrity_error(db, "INSERT INTO users (email, password_hash, full_name) VALUES ('UPPER@x.io', 'h', 'Name')", constraint="ck_users_email_lowercase")
    expect_integrity_error(
        db,
        "INSERT INTO occupancy_records (location_id, recorded_at, occupied_count, total_count, source) VALUES (:l, now(), 5, 3, 'MANUAL')",
        {"l": ids["loc"]},
        "ck_occupancy_records_occupied_range",
    )


def test_foreign_keys(db, ids):
    expect_integrity_error(
        db, "INSERT INTO parking_spaces (location_id, code) VALUES (999999, 'Z')", constraint="fk_parking_spaces_location_id"
    )
    insert_reservation(db, ids, ids["spaces"][0], "1 hour", "2 hours")
    # ON DELETE RESTRICT: a space with reservations cannot be deleted
    expect_integrity_error(db, "DELETE FROM parking_spaces WHERE id = :s", {"s": ids["spaces"][0]})
    # ON DELETE CASCADE: deleting a location without reservations deletes its spaces
    db.execute(text("DELETE FROM reservations"))
    db.execute(text("DELETE FROM parking_locations WHERE id = :l"), {"l": ids["loc"]})
    db.commit()
    assert db.execute(text("SELECT count(*) FROM parking_spaces")).scalar() == 0


def test_trigger_blocks_booking_out_of_service_space(db, ids):
    db.execute(text("UPDATE parking_spaces SET status = 'OUT_OF_SERVICE' WHERE id = :s"), {"s": ids["spaces"][0]})
    db.commit()
    with pytest.raises(IntegrityError) as exc:
        insert_reservation(db, ids, ids["spaces"][0], "1 hour", "2 hours")
    db.rollback()
    assert "out of service" in str(exc.value.orig)


def test_trigger_touches_status_updated_at(db, ids):
    s = ids["spaces"][0]
    db.execute(text("UPDATE parking_spaces SET status_updated_at = now() - interval '1 day' WHERE id = :s"), {"s": s})
    db.commit()
    db.execute(text("UPDATE parking_spaces SET status = 'OCCUPIED' WHERE id = :s"), {"s": s})
    db.commit()
    age = db.execute(text("SELECT now() - status_updated_at < interval '1 minute' FROM parking_spaces WHERE id = :s"), {"s": s}).scalar()
    assert age is True


def test_trigger_records_occupancy_snapshot_and_computed_rate(db, ids):
    insert_reservation(db, ids, ids["spaces"][0], "-10 minutes", "1 hour")
    row = db.execute(
        text("SELECT occupied_count, total_count, occupancy_rate, source FROM occupancy_records WHERE location_id = :l"),
        {"l": ids["loc"]},
    ).one()
    assert row.occupied_count == 1 and row.total_count == 2
    assert float(row.occupancy_rate) == 0.5  # generated column
    assert row.source == "RESERVATION"


def test_view_and_life_cycle_function(db, ids):
    s1, s2 = ids["spaces"]
    insert_reservation(db, ids, s1, "-10 minutes", "1 hour")  # in progress
    insert_reservation(db, ids, s2, "-3 hours", "-1 hour")  # finished
    v = db.execute(text("SELECT * FROM v_location_availability WHERE location_id = :l"), {"l": ids["loc"]}).mappings().one()
    assert (v["total_spaces"], v["reserved_spaces"], v["free_spaces"]) == (2, 1, 1)

    changed = db.execute(text("SELECT fn_refresh_reservation_statuses()")).scalar()
    db.commit()
    assert changed == 2
    statuses = dict(db.execute(text("SELECT space_id, status FROM reservations")).all())
    assert statuses == {s1: "ACTIVE", s2: "COMPLETED"}

    rev = db.execute(text("SELECT reservations, revenue FROM v_daily_revenue WHERE location_id = :l"), {"l": ids["loc"]}).all()
    assert sum(r.reservations for r in rev) == 2 and sum(r.revenue for r in rev) == 2
