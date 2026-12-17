from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Numeric, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ReservationStatus


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="time_order"),
        CheckConstraint("total_price >= 0", name="price_positive"),
        CheckConstraint(
            "(status = 'CANCELLED') = (cancelled_at IS NOT NULL)", name="cancelled_at_consistent"
        ),
        # No double booking: two blocking reservations of the same space can never
        # overlap in time. Enforced by PostgreSQL itself (needs btree_gist), so it is
        # race-free even under concurrent requests.
        ExcludeConstraint(
            ("space_id", "="),
            (text("tstzrange(start_time, end_time, '[)')"), "&&"),
            name="excl_reservations_no_overlap",
            using="gist",
            where=text("status IN ('PENDING', 'CONFIRMED', 'ACTIVE')"),
        ),
        Index("ix_reservations_user_start", "user_id", "start_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    space_id: Mapped[int] = mapped_column(ForeignKey("parking_spaces.id", ondelete="RESTRICT"), index=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id", ondelete="SET NULL"))
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus, name="reservation_status"),
        default=ReservationStatus.CONFIRMED,
        server_default=ReservationStatus.CONFIRMED.value,
        index=True,
    )
    total_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="reservations")  # noqa: F821
    space: Mapped["ParkingSpace"] = relationship()  # noqa: F821
    vehicle: Mapped["Vehicle | None"] = relationship()  # noqa: F821
