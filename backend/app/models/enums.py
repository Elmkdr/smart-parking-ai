"""Domain enumerations, stored as native PostgreSQL ENUM types."""
import enum


class UserRole(str, enum.Enum):
    ADMIN = "ADMIN"
    CLIENT = "CLIENT"


class VehicleType(str, enum.Enum):
    CAR = "CAR"
    MOTORCYCLE = "MOTORCYCLE"
    VAN = "VAN"
    EV = "EV"


class SpaceType(str, enum.Enum):
    STANDARD = "STANDARD"
    PMR = "PMR"  # reduced-mobility space
    EV = "EV"  # electric-vehicle charging
    MOTO = "MOTO"


class SpaceStatus(str, enum.Enum):
    """Physical / operational state of a space.

    "Reserved" is deliberately NOT stored here: it depends on the time window and
    is derived from the reservations table (storing it would duplicate data).
    """

    FREE = "FREE"
    OCCUPIED = "OCCUPIED"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"


class ReservationStatus(str, enum.Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


# Reservations in these states hold the space (used by the exclusion constraint).
BLOCKING_STATUSES = (ReservationStatus.PENDING, ReservationStatus.CONFIRMED, ReservationStatus.ACTIVE)


class OccupancySource(str, enum.Enum):
    AI_DETECTION = "AI_DETECTION"
    RESERVATION = "RESERVATION"
    DATASET = "DATASET"
    MANUAL = "MANUAL"


class DetectionMode(str, enum.Enum):
    REAL = "REAL"  # a trained model processed a real uploaded image
    DEMO = "DEMO"  # no model available: sample data, clearly labelled
