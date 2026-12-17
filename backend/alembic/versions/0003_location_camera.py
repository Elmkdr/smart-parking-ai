"""link a parking location to an AI-service camera layout

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("parking_locations", sa.Column("camera_id", sa.String(60), nullable=True))
    # one location per camera (NULLs allowed for lots without a camera)
    op.create_unique_constraint("uq_parking_locations_camera_id", "parking_locations", ["camera_id"])


def downgrade() -> None:
    op.drop_constraint("uq_parking_locations_camera_id", "parking_locations", type_="unique")
    op.drop_column("parking_locations", "camera_id")
