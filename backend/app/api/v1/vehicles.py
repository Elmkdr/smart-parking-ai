"""The current user's vehicles."""
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.deps import CurrentUser, DbSession
from app.models import Vehicle
from app.schemas.vehicle import VehicleCreate, VehicleOut, VehicleUpdate

router = APIRouter(prefix="/vehicles", tags=["vehicles"])

_DUPLICATE = "A vehicle with this plate number is already registered"


def _own_vehicle(db, user, vehicle_id: int) -> Vehicle:
    vehicle = db.get(Vehicle, vehicle_id)
    if vehicle is None or vehicle.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Vehicle not found")
    return vehicle


@router.get("", response_model=list[VehicleOut])
def list_my_vehicles(user: CurrentUser, db: DbSession):
    """Your vehicles."""
    return db.scalars(select(Vehicle).where(Vehicle.user_id == user.id).order_by(Vehicle.created_at)).all()


@router.post("", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def add_vehicle(data: VehicleCreate, user: CurrentUser, db: DbSession):
    """Register a vehicle; plate numbers are unique across the platform (409 if taken)."""
    vehicle = Vehicle(user_id=user.id, **data.model_dump())
    db.add(vehicle)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail=_DUPLICATE) from None
    db.refresh(vehicle)
    return vehicle


@router.patch("/{vehicle_id}", response_model=VehicleOut)
def update_vehicle(vehicle_id: int, data: VehicleUpdate, user: CurrentUser, db: DbSession):
    """Update one of your vehicles (404 for another user's vehicle)."""
    vehicle = _own_vehicle(db, user, vehicle_id)
    for field, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(vehicle, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail=_DUPLICATE) from None
    db.refresh(vehicle)
    return vehicle


@router.delete("/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vehicle(vehicle_id: int, user: CurrentUser, db: DbSession) -> None:
    """Delete one of your vehicles; past reservations keep existing without a vehicle."""
    # Past reservations keep existing: their vehicle_id becomes NULL (ON DELETE SET NULL).
    db.delete(_own_vehicle(db, user, vehicle_id))
    db.commit()
