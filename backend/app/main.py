"""Smart Parking AI - main backend (FastAPI).

Run:  uvicorn app.main:app --reload --port 8000
Docs: http://localhost:8000/docs (Swagger UI) and /redoc
"""
import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

from app.api.v1 import api_router
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.errors import DomainError

logger = logging.getLogger("smart_parking")
settings = get_settings()

app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    description=(
        "REST API of the Smart Parking AI platform: authentication (JWT), parking locations and "
        "spaces, reservations, administration statistics, AI detection (through the separate AI "
        "service), occupancy forecasts and recommendations. Roles: **ADMIN**, **CLIENT**.\n\n"
        "Authenticate with `POST /api/v1/auth/login` and send `Authorization: Bearer <token>`. "
        "Errors are returned as `{\"detail\": ...}` (validation errors also list `errors[]`)."
    ),
    openapi_tags=[
        {"name": "auth", "description": "Registration, login, current user."},
        {"name": "users", "description": "Own profile (any user); user management (ADMIN)."},
        {"name": "vehicles", "description": "The current user's vehicles."},
        {"name": "parking locations", "description": "Car parks and their spaces: public read, ADMIN write."},
        {"name": "parking spaces", "description": "A single space (ADMIN write)."},
        {"name": "reservations", "description": "Booking, cancellation and history; ADMIN management."},
        {"name": "statistics (admin)", "description": "Dashboard figures (ADMIN)."},
        {"name": "AI detection", "description": "Space occupancy from camera images, via the separate AI service (ADMIN)."},
        {"name": "predictions & recommendations",
         "description": "Occupancy forecasts learned from real recorded car parks, and explained recommendations."},
        {"name": "health", "description": "Liveness and database check."},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,  # the API uses bearer tokens, not cookies
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


# ---- uniform error responses: {"detail": ...} -------------------------------------
@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError):
    # Keep FastAPI's per-field list but make messages readable for the frontend.
    errors = [
        {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"].removeprefix("Value error, ")}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": errors[0]["message"] if len(errors) == 1 else "Invalid input", "errors": errors},
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(_: Request, exc: IntegrityError):
    logger.warning("integrity error: %s", exc.orig)
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": "The operation conflicts with existing data"})


@app.exception_handler(OperationalError)
async def db_unavailable_handler(_: Request, exc: OperationalError):
    logger.error("database error: %s", exc.orig)
    return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": "Database unavailable"})


app.include_router(api_router)


@app.get("/health", tags=["health"])
def health():
    """Liveness + database connectivity check."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    except Exception:  # noqa: BLE001 - report, never crash the probe
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "unreachable"})
