from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, SmallInteger, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import SpaceStatus, SpaceType


class ParkingSpace(Base):
    __tablename__ = "parking_spaces"
    __table_args__ = (UniqueConstraint("location_id", "code", name="uq_parking_spaces_location_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("parking_locations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(20))  # e.g. "A-01"
    level: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    space_type: Mapped[SpaceType] = mapped_column(
        Enum(SpaceType, name="space_type"), default=SpaceType.STANDARD, server_default=SpaceType.STANDARD.value
    )
    status: Mapped[SpaceStatus] = mapped_column(
        Enum(SpaceStatus, name="space_status"), default=SpaceStatus.FREE, server_default=SpaceStatus.FREE.value
    )
    # Outline of the space in the camera image: [[x, y], ...] normalised to [0, 1].
    # Used by the AI detection module; NULL when the lot has no camera.
    polygon: Mapped[list | None] = mapped_column(JSONB)
    status_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    location: Mapped["ParkingLocation"] = relationship(back_populates="spaces")  # noqa: F821
