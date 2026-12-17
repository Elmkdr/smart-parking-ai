from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, Numeric, String, Text, Time, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ParkingLocation(Base):
    __tablename__ = "parking_locations"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="latitude_range"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="longitude_range"),
        CheckConstraint("hourly_rate >= 0", name="hourly_rate_positive"),
        # Either open 24h, or both times given and closing after opening (no overnight lots).
        CheckConstraint(
            "is_24h OR (opening_time IS NOT NULL AND closing_time IS NOT NULL AND closing_time > opening_time)",
            name="opening_hours_valid",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(80), index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    is_24h: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    opening_time: Mapped[time | None] = mapped_column(Time)
    closing_time: Mapped[time | None] = mapped_column(Time)
    image_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Camera layout in the AI service (e.g. "pklot-ufpr05"); NULL when the lot has no camera.
    camera_id: Mapped[str | None] = mapped_column(String(60), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    spaces: Mapped[list["ParkingSpace"]] = relationship(  # noqa: F821
        back_populates="location", cascade="all, delete-orphan", order_by="ParkingSpace.code"
    )
