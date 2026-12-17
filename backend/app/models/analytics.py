"""Tables fed by the AI module and by occupancy tracking."""
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import DetectionMode, OccupancySource


class OccupancyRecord(Base):
    """A snapshot of how many spaces of a location were occupied at a given time."""

    __tablename__ = "occupancy_records"
    __table_args__ = (
        CheckConstraint("total_count > 0", name="total_positive"),
        CheckConstraint("occupied_count BETWEEN 0 AND total_count", name="occupied_range"),
        UniqueConstraint("location_id", "recorded_at", "source", name="uq_occupancy_records_loc_time_src"),
        Index("ix_occupancy_records_loc_time", "location_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("parking_locations.id", ondelete="CASCADE"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    occupied_count: Mapped[int] = mapped_column(Integer)
    total_count: Mapped[int] = mapped_column(Integer)
    # Derived column computed by PostgreSQL, so it can never be inconsistent.
    occupancy_rate: Mapped[float] = mapped_column(
        Numeric(5, 4), Computed("occupied_count::numeric / total_count", persisted=True)
    )
    source: Mapped[OccupancySource] = mapped_column(Enum(OccupancySource, name="occupancy_source"))


class AIPrediction(Base):
    """Occupancy forecast produced by the prediction model for a future time."""

    __tablename__ = "ai_predictions"
    __table_args__ = (
        CheckConstraint("predicted_rate BETWEEN 0 AND 1", name="rate_range"),
        CheckConstraint("predicted_free >= 0", name="free_positive"),
        UniqueConstraint(
            "location_id", "target_time", "model_version", name="uq_ai_predictions_loc_time_version"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("parking_locations.id", ondelete="CASCADE"), index=True)
    target_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    predicted_rate: Mapped[float] = mapped_column(Float)
    predicted_free: Mapped[int] = mapped_column(Integer)
    model_name: Mapped[str] = mapped_column(String(80))
    model_version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DetectionRun(Base):
    """One analysed image: counts, annotated output and the per-space details."""

    __tablename__ = "detection_runs"
    __table_args__ = (
        CheckConstraint("occupied_count + free_count = total_spaces", name="counts_consistent"),
        CheckConstraint("occupancy_rate BETWEEN 0 AND 1", name="rate_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int | None] = mapped_column(
        ForeignKey("parking_locations.id", ondelete="SET NULL"), index=True
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    mode: Mapped[DetectionMode] = mapped_column(Enum(DetectionMode, name="detection_mode"))
    method: Mapped[str] = mapped_column(String(40))  # "classifier" | "yolo"
    model_name: Mapped[str] = mapped_column(String(80))
    model_version: Mapped[str | None] = mapped_column(String(40))
    total_spaces: Mapped[int] = mapped_column(Integer)
    occupied_count: Mapped[int] = mapped_column(Integer)
    free_count: Mapped[int] = mapped_column(Integer)
    occupancy_rate: Mapped[float] = mapped_column(Float)
    source_image_path: Mapped[str | None] = mapped_column(String(500))
    annotated_image_path: Mapped[str | None] = mapped_column(String(500))
    results: Mapped[dict | None] = mapped_column(JSONB)  # per-space label + confidence
    inference_ms: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
