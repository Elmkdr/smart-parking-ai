# Database design

PostgreSQL holds all application data. The column-by-column schema, every
constraint, and the entity-relationship diagram are generated from the models in
**[DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)**. This page explains the design.

## Entities

The specification asked for 7 entities. They map to 8 tables: detection runs got
their own table.

| Table | Entity | Holds |
|---|---|---|
| `users` | Users | accounts, the bcrypt password hash, role `ADMIN` / `CLIENT`, active flag |
| `vehicles` | Vehicles | a user's vehicles; the plate number is unique |
| `parking_locations` | ParkingLocations | car parks: address, coordinates, hourly rate, opening hours or 24 h, active flag, optional `camera_id` linking it to a camera of the AI service |
| `parking_spaces` | ParkingSpaces | spaces of a car park: code, level, type (standard, PMR, EV, moto), physical status, optional outline in the camera image |
| `reservations` | Reservations | a booking of one space by one user for `[start_time, end_time)`, with its status and fixed price |
| `occupancy_records` | OccupancyRecords | timestamped occupancy snapshots of a car park, with their source (`RESERVATION`, `AI_DETECTION`, …) |
| `ai_predictions` | AIPredictions | forecasts served by the prediction model: predicted rate and free spaces per car park, time and model version |
| `detection_runs` | (AI detection results) | every analysed image: method, model, counts, per-space results (JSONB), and the paths of the stored images |

**Relationships:**
* A user has many vehicles and many reservations.
* A location has many spaces, occupancy records, predictions and detection runs.
* A space has many reservations.
* A reservation may name one of the user's vehicles.

## Normalisation

The schema is in third normal form:

* **No derived values are stored, with two exceptions:**
  * The **price** of a reservation is copied at booking time, because it must not
    change when the car park's rate changes later.
  * `occupancy_records.occupancy_rate` is a **stored generated column**
    (`occupied_count / total_count`), computed by PostgreSQL, so it can never
    disagree with its inputs.
* **Live counts are never stored.** Free, occupied and reserved counts per car
  park are computed by a view (below), so there is nothing to keep in sync.
* **Enumerations are PostgreSQL enum types:** `user_role`, `space_status`,
  `space_type`, `reservation_status`, `vehicle_type`, `occupancy_source`,
  `detection_mode`. A value outside the list cannot be stored.
* **Two values are kept as JSONB on purpose:**
  * `parking_spaces.polygon`: a space's outline, a short list of points that is
    always read and written as a whole.
  * `detection_runs.results`: the per-space result of one run, a snapshot that is
    never queried field by field.

## Integrity rules enforced by the database

The API checks everything too, but the database is the final authority. These
rules hold even for data written by a script, a second instance, or two
simultaneous requests.

| Rule | How |
|---|---|
| **No double booking** of a space | exclusion constraint `excl_reservations_no_overlap`: `EXCLUDE USING gist (space_id WITH =, tstzrange(start_time, end_time, '[)') WITH &&) WHERE status IN ('PENDING','CONFIRMED','ACTIVE')`, using the `btree_gist` extension. Cancelled and completed bookings do not block |
| A reservation ends after it starts; its price is ≥ 0; `cancelled_at` is set exactly when the status is `CANCELLED` | check constraints on `reservations` |
| Only a space in service, in an active car park, can be booked | trigger `trg_reservations_check_bookable` (below) |
| Coordinates are in range; the rate is ≥ 0; opening hours are valid (24 h, or both times given with closing after opening) | check constraints on `parking_locations` |
| E-mails are stored in lower case and unique; names have at least 2 characters | check and unique constraints on `users` |
| A space code is unique within its car park; a plate is unique; a car park name is unique; a camera is linked to at most one car park | unique constraints |
| Occupancy snapshots: `0 ≤ occupied ≤ total`, `total > 0`; predictions: rate in [0, 1], free ≥ 0; detection runs: `occupied + free = total` | check constraints |

### What happens on delete

| Foreign key | ON DELETE | Why |
|---|---|---|
| `reservations.user_id`, `reservations.space_id` | **RESTRICT** | reservations are financial records. A user, space or car park with reservations cannot be deleted; it is deactivated or put out of service instead (the API explains this with a 409) |
| `reservations.vehicle_id` | SET NULL | deleting a vehicle keeps the past bookings |
| `vehicles.user_id` | CASCADE | a user's vehicles go with the account |
| `parking_spaces.location_id`, `occupancy_records.location_id`, `ai_predictions.location_id` | CASCADE | they belong to the car park |
| `detection_runs.location_id`, `detection_runs.created_by` | SET NULL | the history of AI runs is kept |

Indexes support the frequent queries: reservations by space, by status, and by
user and start time; occupancy records by car park and time; detection runs by
date; users by e-mail.

## Server-side logic

These objects live in [`database/views_triggers.sql`](../database/views_triggers.sql)
and are installed by migration `0002`. The script is idempotent.

| Object | Kind | What it does |
|---|---|---|
| `v_location_availability` | view | **Live availability per car park.** `total` = spaces in service; `occupied` = spaces whose physical status is OCCUPIED (set by an operator or by AI detection); `reserved` = free spaces held **right now** by a pending, confirmed or active reservation; `free` = the rest. Used by every availability figure in the API |
| `v_daily_revenue` | view | Revenue and bookings per day (in the application time zone) and car park, excluding cancelled reservations. Feeds the revenue chart and KPIs |
| `fn_refresh_reservation_statuses()` | function | Life cycle: CONFIRMED → ACTIVE once the start time is reached; CONFIRMED / ACTIVE → COMPLETED once the end time has passed. The API calls it before reading reservations, so statuses are always current without a scheduler |
| `trg_reservations_check_bookable` | trigger (before insert / update) | Refuses a new booking on a space that is out of service or in an inactive car park |
| `trg_parking_spaces_touch_status` | trigger (before update) | Sets `status_updated_at` whenever a space's status changes |
| `trg_reservations_occupancy_snapshot` | trigger (after insert / status change) | Writes the car park's occupancy (occupied + reserved) into `occupancy_records` with source `RESERVATION`, building the occupancy history |

## Access and environments

* `database/setup_database.py` creates the login role **`smart_parking_app`**. It is
  not a superuser and cannot create roles or databases; it owns only the two
  application databases:
  * **`smart_parking`**: the application;
  * **`smart_parking_test`**: emptied and rebuilt by the backend tests, which refuse
    to run if it is the same as the main database.
* The superuser password is asked for once, at a hidden prompt, and is never stored.
* **Migrations** (Alembic, `backend/alembic/versions/`):
  * `0001` initial schema (tables, enums, constraints, `btree_gist`);
  * `0002` views, function and triggers;
  * `0003` link between a car park and a camera.

  `alembic upgrade head` applies them; `downgrade base` removes them. The backend
  tests run both directions at every session.
* `docs/DATABASE_SCHEMA.md` is regenerated with
  `backend/.venv/Scripts/python docs/tools/build_db_docs.py`.
