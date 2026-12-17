"""Registration, login (JSON and OAuth2 form), current user."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.deps import CurrentUser, DbSession
from app.core.rate_limit import login_throttle
from app.core.security import DUMMY_HASH, create_access_token, hash_password, verify_password
from app.models import User, UserRole
from app.schemas.user import Token, UserLogin, UserOut, UserRegister

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_for(user: User) -> Token:
    token, lifetime = create_access_token(user.id, user.role.value)
    return Token(access_token=token, expires_in=lifetime, user=UserOut.model_validate(user))


def _authenticate(db, request: Request, email: str, password: str) -> Token:
    email = email.lower().strip()
    key = f"{request.client.host if request.client else '-'}:{email}"
    wait = login_throttle.is_blocked(key)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed attempts. Try again in {wait // 60 + 1} minutes.",
            headers={"Retry-After": str(wait)},
        )
    user = db.scalar(select(User).where(User.email == email))
    # Always run bcrypt, even for unknown e-mails, so timing does not leak existence.
    ok = verify_password(password, user.password_hash if user else DUMMY_HASH)
    if not user or not ok:
        login_throttle.record_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="This account has been deactivated")
    login_throttle.reset(key)
    return _token_for(user)


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(data: UserRegister, db: DbSession) -> Token:
    """Create a CLIENT account (admins are created by other admins or the seed script)."""
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        phone=data.phone,
        role=UserRole.CLIENT,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="An account with this email already exists") from None
    db.refresh(user)
    return _token_for(user)


@router.post("/login", response_model=Token)
def login(data: UserLogin, request: Request, db: DbSession) -> Token:
    """Log in with e-mail and password; returns a JWT bearer token and the user.

    After 5 failed attempts for the same client address and e-mail within 15 minutes, further attempts are refused with 429 (and a Retry-After header) until the oldest of those failures is 15 minutes old. A deactivated account gets 403.
    """
    return _authenticate(db, request, data.email, data.password)


@router.post("/token", response_model=Token, include_in_schema=True, summary="OAuth2 form login (Swagger UI)")
def login_form(form: Annotated[OAuth2PasswordRequestForm, Depends()], request: Request, db: DbSession) -> Token:
    """Same as POST /auth/login, with an OAuth2 form (username = e-mail); used by the Authorize button of Swagger UI."""
    return _authenticate(db, request, form.username, form.password)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    """The authenticated user."""
    return user
