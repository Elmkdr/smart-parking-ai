from fastapi import APIRouter

from app.api.v1 import auth, detections, locations, predictions, reservations, spaces, stats, users, vehicles

api_router = APIRouter(prefix="/api/v1")
for module in (auth, users, vehicles, locations, spaces, reservations, stats, detections, predictions):
    api_router.include_router(module.router)
