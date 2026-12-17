-- =============================================================================
-- Smart Parking AI - server-side logic (PostgreSQL 13+)
-- Applied by the Alembic migration "0002_views_triggers"; idempotent.
--   * 2 views used by the API for availability and revenue statistics
--   * 1 function that moves reservations through their life cycle
--   * 3 triggers: integrity safety net, timestamp maintenance, occupancy history
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Life cycle: CONFIRMED -> ACTIVE when the start time is reached,
--             CONFIRMED/ACTIVE -> COMPLETED when the end time is passed.
-- Called by the API before reading reservations (lazy evaluation, no cron needed).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_refresh_reservation_statuses()
RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n_active    integer;
    n_completed integer;
BEGIN
    UPDATE reservations
       SET status = 'COMPLETED'
     WHERE status IN ('CONFIRMED', 'ACTIVE')
       AND end_time <= now();
    GET DIAGNOSTICS n_completed = ROW_COUNT;

    UPDATE reservations
       SET status = 'ACTIVE'
     WHERE status = 'CONFIRMED'
       AND start_time <= now()
       AND end_time > now();
    GET DIAGNOSTICS n_active = ROW_COUNT;

    RETURN n_active + n_completed;
END;
$$;

-- -----------------------------------------------------------------------------
-- View: real-time availability per location.
--   total      = spaces in service
--   occupied   = physically occupied (camera / AI / operator)
--   reserved   = free spaces held right now by a reservation
--   free       = total - occupied - reserved
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_location_availability AS
SELECT
    l.id                                                            AS location_id,
    l.name,
    COUNT(s.id) FILTER (WHERE s.status <> 'OUT_OF_SERVICE')         AS total_spaces,
    COUNT(s.id) FILTER (WHERE s.status = 'OUT_OF_SERVICE')          AS out_of_service,
    COUNT(s.id) FILTER (WHERE s.status = 'OCCUPIED')                AS occupied_spaces,
    COUNT(s.id) FILTER (WHERE s.status = 'FREE' AND r.space_id IS NOT NULL) AS reserved_spaces,
    COUNT(s.id) FILTER (WHERE s.status = 'FREE' AND r.space_id IS NULL)     AS free_spaces
FROM parking_locations l
LEFT JOIN parking_spaces s ON s.location_id = l.id
LEFT JOIN LATERAL (
    SELECT rr.space_id
      FROM reservations rr
     WHERE rr.space_id = s.id
       AND rr.status IN ('PENDING', 'CONFIRMED', 'ACTIVE')
       AND now() <@ tstzrange(rr.start_time, rr.end_time, '[)')
     LIMIT 1
) r ON true
GROUP BY l.id, l.name;

-- -----------------------------------------------------------------------------
-- View: revenue per day and location (cancelled reservations excluded).
-- The day is taken in the application time zone (see APP_TIMEZONE).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_daily_revenue AS
SELECT
    (r.start_time AT TIME ZONE 'Africa/Tunis')::date AS day,
    s.location_id,
    COUNT(*)                                          AS reservations,
    SUM(r.total_price)                                AS revenue
FROM reservations r
JOIN parking_spaces s ON s.id = r.space_id
WHERE r.status <> 'CANCELLED'
GROUP BY 1, 2;

-- -----------------------------------------------------------------------------
-- Trigger 1: a reservation can only target a bookable space (safety net under
-- the API checks: protects data written by any other client or script).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_check_space_bookable()
RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_space_status  space_status;
    v_loc_active    boolean;
BEGIN
    IF NEW.status NOT IN ('PENDING', 'CONFIRMED') THEN
        RETURN NEW;  -- only new bookings are checked, not life-cycle updates
    END IF;

    SELECT s.status, l.is_active
      INTO v_space_status, v_loc_active
      FROM parking_spaces s
      JOIN parking_locations l ON l.id = s.location_id
     WHERE s.id = NEW.space_id;

    IF v_space_status = 'OUT_OF_SERVICE' THEN
        RAISE EXCEPTION 'space % is out of service', NEW.space_id
            USING ERRCODE = 'check_violation', CONSTRAINT = 'trg_space_bookable';
    END IF;
    IF NOT v_loc_active THEN
        RAISE EXCEPTION 'parking location of space % is not active', NEW.space_id
            USING ERRCODE = 'check_violation', CONSTRAINT = 'trg_space_bookable';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_reservations_check_bookable ON reservations;
CREATE TRIGGER trg_reservations_check_bookable
    BEFORE INSERT OR UPDATE OF space_id, start_time, end_time ON reservations
    FOR EACH ROW EXECUTE FUNCTION fn_check_space_bookable();

-- -----------------------------------------------------------------------------
-- Trigger 2: keep parking_spaces.status_updated_at in step with status changes.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_touch_space_status()
RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status THEN
        NEW.status_updated_at := now();
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_parking_spaces_touch_status ON parking_spaces;
CREATE TRIGGER trg_parking_spaces_touch_status
    BEFORE UPDATE OF status ON parking_spaces
    FOR EACH ROW EXECUTE FUNCTION fn_touch_space_status();

-- -----------------------------------------------------------------------------
-- Trigger 3: occupancy history. Whenever a reservation is created or changes
-- status, store a snapshot of the location's occupancy (occupied + reserved)
-- in occupancy_records (source = RESERVATION). This history feeds the charts.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_snapshot_occupancy()
RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_location_id integer;
    v_total       integer;
    v_busy        integer;
BEGIN
    SELECT location_id INTO v_location_id FROM parking_spaces WHERE id = NEW.space_id;

    SELECT total_spaces, occupied_spaces + reserved_spaces
      INTO v_total, v_busy
      FROM v_location_availability
     WHERE location_id = v_location_id;

    IF v_total IS NULL OR v_total = 0 THEN
        RETURN NULL;
    END IF;

    INSERT INTO occupancy_records (location_id, recorded_at, occupied_count, total_count, source)
    VALUES (v_location_id, now(), LEAST(v_busy, v_total), v_total, 'RESERVATION')
    ON CONFLICT ON CONSTRAINT uq_occupancy_records_loc_time_src
    DO UPDATE SET occupied_count = EXCLUDED.occupied_count,
                  total_count    = EXCLUDED.total_count;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_reservations_occupancy_snapshot ON reservations;
CREATE TRIGGER trg_reservations_occupancy_snapshot
    AFTER INSERT OR UPDATE OF status ON reservations
    FOR EACH ROW EXECUTE FUNCTION fn_snapshot_occupancy();
