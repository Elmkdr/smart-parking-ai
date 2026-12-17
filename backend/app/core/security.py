"""Password hashing (bcrypt) and JWT access tokens."""
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings

# bcrypt only uses the first 72 bytes of a password; longer ones are rejected
# by input validation instead of being silently truncated.
BCRYPT_MAX_BYTES = 72


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


# A valid hash of a random value, used to keep login timing constant when the
# e-mail does not exist (prevents user enumeration by response time).
DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    """Return (token, lifetime in seconds)."""
    s = get_settings()
    lifetime = s.access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=lifetime),
        "type": "access",
    }
    return jwt.encode(payload, s.jwt_secret_key, algorithm=s.jwt_algorithm), lifetime


def decode_access_token(token: str) -> dict:
    """Decode and verify a token. Raises jwt.PyJWTError if invalid or expired."""
    s = get_settings()
    payload = jwt.decode(
        token, s.jwt_secret_key, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub"]}
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload
