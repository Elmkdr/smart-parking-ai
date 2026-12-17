"""Own profile (any user) and user management (admin)."""
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select

from app.core.deps import AdminUser, CurrentUser, DbSession
from app.core.security import hash_password, verify_password
from app.models import Reservation, User, UserRole, Vehicle
from app.schemas.common import Page
from app.schemas.user import PasswordChange, UserAdminOut, UserAdminUpdate, UserOut, UserUpdateMe

router = APIRouter(prefix="/users", tags=["users"])


# ---- own profile -----------------------------------------------------------------
@router.patch("/me", response_model=UserOut)
def update_me(data: UserUpdateMe, user: CurrentUser, db: DbSession) -> User:
    """Update your own name and phone number (role and e-mail cannot be changed here)."""
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "full_name" and value is None:
            continue
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


@router.put("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: PasswordChange, user: CurrentUser, db: DbSession) -> None:
    """Change your own password; the current one is required. The new one must be 8+ characters with a letter and a digit."""
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    user.password_hash = hash_password(data.new_password)
    db.commit()


# ---- administration --------------------------------------------------------------
def _with_counts(db, users: list[User]) -> list[UserAdminOut]:
    ids = [u.id for u in users]
    res = dict(
        db.execute(
            select(Reservation.user_id, func.count()).where(Reservation.user_id.in_(ids)).group_by(Reservation.user_id)
        ).all()
    )
    veh = dict(
        db.execute(select(Vehicle.user_id, func.count()).where(Vehicle.user_id.in_(ids)).group_by(Vehicle.user_id)).all()
    )
    return [
        UserAdminOut.model_validate(u).model_copy(
            update={"reservations_count": res.get(u.id, 0), "vehicles_count": veh.get(u.id, 0)}
        )
        for u in users
    ]


@router.get("", response_model=Page[UserAdminOut])
def list_users(
    _: AdminUser,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100, description="search in name / email"),
    role: UserRole | None = None,
    is_active: bool | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Admin: users with their number of reservations and vehicles; search, filter by role / active state, paginated."""
    stmt = select(User)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like)))
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    users = db.scalars(stmt.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)).all()
    return Page(items=_with_counts(db, list(users)), total=total, limit=limit, offset=offset)


def _get_user(db, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("/{user_id}", response_model=UserAdminOut)
def get_user(user_id: int, _: AdminUser, db: DbSession):
    """Admin: one user with their reservation and vehicle counts."""
    return _with_counts(db, [_get_user(db, user_id)])[0]


@router.patch("/{user_id}", response_model=UserAdminOut)
def update_user(user_id: int, data: UserAdminUpdate, admin: AdminUser, db: DbSession):
    """Admin: change a user's name, phone, role or active state. An administrator cannot demote or deactivate their own account (409)."""
    user = _get_user(db, user_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if user.id == admin.id and (changes.get("role") == UserRole.CLIENT or changes.get("is_active") is False):
        # Prevents an administrator from locking themselves (and possibly everyone) out.
        raise HTTPException(status.HTTP_409_CONFLICT, detail="You cannot demote or deactivate your own account")
    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return _with_counts(db, [user])[0]


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin: AdminUser, db: DbSession) -> None:
    """Admin: delete a user. Refused (409) for your own account and for users who have reservations (financial records are kept): deactivate them instead."""
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="You cannot delete your own account")
    if db.scalar(select(func.count()).where(Reservation.user_id == user.id)):
        # Reservations are financial records (FK ON DELETE RESTRICT): keep them.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This user has reservations and cannot be deleted; deactivate the account instead",
        )
    db.delete(user)
    db.commit()
