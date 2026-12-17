"""Single parking space management (admin)."""
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import AdminUser, DbSession
from app.models import ParkingSpace, Reservation
from app.schemas.parking import SpaceOut, SpaceUpdate

router = APIRouter(prefix="/spaces", tags=["parking spaces"])


def _get_space(db, space_id: int) -> ParkingSpace:
    space = db.get(ParkingSpace, space_id)
    if space is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Parking space not found")
    return space


@router.get("/{space_id}", response_model=SpaceOut)
def get_space(space_id: int, db: DbSession):
    """One parking space."""
    return _get_space(db, space_id)


@router.patch("/{space_id}", response_model=SpaceOut)
def update_space(space_id: int, data: SpaceUpdate, _: AdminUser, db: DbSession):
    """Admin: change a space's code, level, type, status (FREE / OCCUPIED / OUT_OF_SERVICE) or camera outline (polygon, normalised to [0, 1]; null removes it)."""
    space = _get_space(db, space_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        if field != "polygon" and value is None:
            continue
        setattr(space, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This space code already exists in the location") from None
    db.refresh(space)
    return space


@router.delete("/{space_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_space(space_id: int, _: AdminUser, db: DbSession) -> None:
    """Admin: delete a space. Refused (409) if it has reservations: set it OUT_OF_SERVICE instead."""
    space = _get_space(db, space_id)
    if db.scalar(select(func.count()).where(Reservation.space_id == space.id)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This space has reservations and cannot be deleted; set it OUT_OF_SERVICE instead",
        )
    db.delete(space)
    db.commit()
