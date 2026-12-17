"""views, life-cycle function and triggers (database/views_triggers.sql)

Revision ID: 0002
Revises: 0001
"""
from pathlib import Path

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[3] / "database" / "views_triggers.sql"


def upgrade() -> None:
    # The file is idempotent (CREATE OR REPLACE / DROP IF EXISTS) and contains
    # dollar-quoted PL/pgSQL bodies, so it is sent as a single script.
    op.execute(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_reservations_occupancy_snapshot ON reservations;
        DROP TRIGGER IF EXISTS trg_parking_spaces_touch_status ON parking_spaces;
        DROP TRIGGER IF EXISTS trg_reservations_check_bookable ON reservations;
        DROP FUNCTION IF EXISTS fn_snapshot_occupancy();
        DROP FUNCTION IF EXISTS fn_touch_space_status();
        DROP FUNCTION IF EXISTS fn_check_space_bookable();
        DROP FUNCTION IF EXISTS fn_refresh_reservation_statuses();
        DROP VIEW IF EXISTS v_daily_revenue;
        DROP VIEW IF EXISTS v_location_availability;
        """
    )
