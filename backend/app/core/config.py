"""Application settings, loaded from environment variables / the backend .env file.

Secrets (database password, JWT key) are never hard-coded: see .env.example.
"""
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Smart Parking AI"
    environment: str = "development"

    database_url: str = Field(..., description="postgresql+psycopg://user:pass@host:port/db")
    test_database_url: str | None = None

    jwt_secret_key: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Opening hours of parking locations are expressed in this time zone.
    app_timezone: str = "Africa/Tunis"

    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Business rules
    max_reservation_hours: int = 24
    max_advance_booking_days: int = 30

    # Initial administrator (created by `python -m app.seed`)
    admin_email: str = "admin@example.com"
    admin_password: str | None = None

    # Internal AI service (separate process), used from Phase 6 on
    ai_service_url: str = "http://127.0.0.1:8001"
    ai_service_api_key: str | None = None
    ai_service_timeout_s: float = 120.0

    # Uploaded and annotated detection images (outside the code, git-ignored)
    media_dir: Path = BACKEND_DIR / "media"
    max_upload_mb: float = 50

    @field_validator("app_timezone")
    @classmethod
    def _valid_tz(cls, v: str) -> str:
        ZoneInfo(v)  # raises if unknown
        return v

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
