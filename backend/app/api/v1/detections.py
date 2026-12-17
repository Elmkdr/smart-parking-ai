"""AI detection (admin): run the separate AI service on an image or video of a
parking location, store the measured result, optionally apply it to the live
space statuses. Nothing here invents a result: if the service is unavailable
the request fails with a clear message."""
from __future__ import annotations

import base64
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.deps import AdminUser, DbSession
from app.models import (
    DetectionMode,
    DetectionRun,
    OccupancyRecord,
    OccupancySource,
    ParkingLocation,
    ParkingSpace,
    SpaceStatus,
)
from app.schemas.common import Page
from app.schemas.detection import (
    AIStatus,
    CameraLocationCreate,
    CameraOut,
    DetectionRunOut,
    DetectionRunSummary,
    SampleOut,
)
from app.schemas.parking import LocationOut
from app.services import ai_client
from app.services.ai_client import AIServiceError

router = APIRouter(prefix="/ai", tags=["AI detection"])

IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/bmp": ".bmp"}
VIDEO_TYPES = {"video/mp4": ".mp4", "video/x-msvideo": ".avi", "video/avi": ".avi", "video/quicktime": ".mov",
               "video/webm": ".webm"}
METHODS = ("classifier", "yolo")

# Approximate public coordinates of the PKLot sites (Curitiba, Brazil)
CAMERA_SITES = {
    "pklot-ufpr04": {"city": "Curitiba", "latitude": -25.4489, "longitude": -49.2316},
    "pklot-ufpr05": {"city": "Curitiba", "latitude": -25.4491, "longitude": -49.2311},
    "pklot-pucpr": {"city": "Curitiba", "latitude": -25.4514, "longitude": -49.2516},
}


def _ai(call, *args, **kw):
    try:
        return call(*args, **kw)
    except AIServiceError as e:
        raise HTTPException(e.status_code, detail=str(e)) from None


# ---- service status, cameras, samples ---------------------------------------------
@router.get("/status", response_model=AIStatus)
def ai_status(_: AdminUser):
    """Never fails: reports whether the AI service can be used, and its models."""
    try:
        return AIStatus(available=True, info=ai_client.info())
    except AIServiceError as e:
        return AIStatus(available=False, error=str(e))


@router.get("/cameras", response_model=list[CameraOut])
def list_cameras(_: AdminUser, db: DbSession):
    """Admin: camera layouts available in the AI service, with the app location linked to each (if any)."""
    linked = {loc.camera_id: loc for loc in db.scalars(select(ParkingLocation).where(ParkingLocation.camera_id.is_not(None)))}
    out = []
    for c in _ai(ai_client.cameras):
        loc = linked.get(c["camera_id"])
        out.append(CameraOut(camera_id=c["camera_id"], name=c["name"], site=c["site"], dataset=c["dataset"],
                             spaces=c["spaces"], location_id=loc.id if loc else None,
                             location_name=loc.name if loc else None))
    return out


@router.post("/cameras/{camera_id}/location", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
def create_camera_location(camera_id: str, _: AdminUser, db: DbSession, data: CameraLocationCreate | None = None):
    """Create a parking location whose spaces (and their outlines) come from the camera layout."""
    data = data or CameraLocationCreate()
    if db.scalar(select(ParkingLocation.id).where(ParkingLocation.camera_id == camera_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="A location is already linked to this camera")
    layout = _ai(ai_client.camera, camera_id)
    site = CAMERA_SITES.get(camera_id, {"city": "Unknown", "latitude": 0.0, "longitude": 0.0})
    loc = ParkingLocation(
        name=data.name or f"{layout['dataset']} camera — {layout['lot']}",
        description=(f"Real camera of the public {layout['dataset']} dataset ({layout['site']}). Its "
                     f"{len(layout['spaces'])} spaces and their outlines come from the official annotation; "
                     "the coordinates on the map are approximate."),
        address=layout["site"][:255], city=site["city"], latitude=site["latitude"], longitude=site["longitude"],
        hourly_rate=data.hourly_rate, is_24h=True, is_active=data.is_active, camera_id=camera_id,
    )
    loc.spaces = [ParkingSpace(code=s["code"], polygon=s["polygon"]) for s in layout["spaces"]]
    db.add(loc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, detail="A location with this name already exists") from None
    db.refresh(loc)
    return loc


@router.get("/samples", response_model=list[SampleOut])
def list_samples(_: AdminUser, db: DbSession, location_id: int = Query(...)):
    """Admin: real test-day sample images of the location's camera, with their official labels (empty for a location without camera)."""
    loc = db.get(ParkingLocation, location_id)
    if loc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Parking location not found")
    if not loc.camera_id:
        return []
    return [SampleOut(**{k: s[k] for k in SampleOut.model_fields}) for s in _ai(ai_client.samples, loc.camera_id)]


@router.get("/samples/{camera_id}/{name}")
def sample_image(camera_id: str, name: str, _: AdminUser):
    """Admin: one sample image (JPEG), served from the AI service."""
    return Response(_ai(ai_client.sample_image, f"{camera_id}/{name}"), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


# ---- detection runs ---------------------------------------------------------------
def _read_upload(file: UploadFile) -> tuple[bytes, str, str]:
    ctype = (file.content_type or "").lower()
    ext = IMAGE_TYPES.get(ctype) or VIDEO_TYPES.get(ctype)
    if ext is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            detail="Upload a JPEG, PNG, WebP or BMP image, or an MP4/AVI/MOV/WebM video")
    limit = int(get_settings().max_upload_mb * 1024 * 1024)
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"File larger than {get_settings().max_upload_mb:g} MB")
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="The file is empty")
    return data, ctype, ext


def _save_media(data: bytes, suffix: str) -> str:
    rel = Path("detections") / datetime.now(UTC).strftime("%Y/%m") / f"{uuid.uuid4().hex}{suffix}"
    path = get_settings().media_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return rel.as_posix()


def _summary(run: DetectionRun, location_name: str | None = None) -> dict:
    r = run.results or {}
    return {
        **{c: getattr(run, c) for c in ("id", "location_id", "mode", "method", "model_name", "model_version",
                                         "total_spaces", "occupied_count", "free_count", "occupancy_rate",
                                         "inference_ms", "created_at")},
        "location_name": location_name,
        "source_kind": (r.get("source") or {}).get("kind"),
        "applied_to_spaces": bool(r.get("applied_to_spaces")),
        "agreement": r.get("agreement"),
    }


@router.post("/detections", response_model=DetectionRunOut, status_code=status.HTTP_201_CREATED)
def run_detection(
    admin: AdminUser,
    db: DbSession,
    location_id: int = Form(...),
    method: str = Form("classifier"),
    apply_to_spaces: bool = Form(False),
    sample_id: str | None = Form(None),
    file: UploadFile | None = File(None),
):
    """Admin: detect the occupancy of a location's spaces from an image or a video (multipart form).

    Give either `file` (JPEG / PNG / WebP / BMP image, or MP4 / AVI / MOV / WebM video) or `sample_id`. `method` = `classifier` (MobileNetV3-Small trained in this project) or `yolo` (COCO-pretrained YOLO11, not trained by us). The AI service measures every in-service space that has an outline; the run and its annotated image are stored. On a sample image the result is compared with the official labels (`agreement`). With `apply_to_spaces`, the live space statuses are updated and an occupancy record (source AI_DETECTION) is stored. If the AI service is unavailable, the request fails (503) — no result is invented.
    """
    if method not in METHODS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"method must be one of {list(METHODS)}")
    if (file is None) == (sample_id is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Give either an uploaded file or a sample_id")
    loc = db.get(ParkingLocation, location_id)
    if loc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Parking location not found")
    spaces = db.scalars(select(ParkingSpace).where(
        ParkingSpace.location_id == loc.id, ParkingSpace.polygon.is_not(None),
        ParkingSpace.status != SpaceStatus.OUT_OF_SERVICE).order_by(ParkingSpace.code)).all()
    if not spaces:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            detail="This location has no in-service space with an outline in the camera image")

    labels = None
    if sample_id is not None:
        sample = next((s for s in _ai(ai_client.samples, loc.camera_id) if s["id"] == sample_id), None) \
            if loc.camera_id else None
        if sample is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Unknown sample for this location's camera")
        data, ctype, ext = _ai(ai_client.sample_image, sample["file"]), "image/jpeg", ".jpg"
        filename, labels = Path(sample["file"]).name, sample["labels"]
        source = {"kind": "sample", "sample_id": sample_id, "taken_at": sample["taken_at"],
                  "weather": sample["weather"], "dataset_split": sample["split"]}
    else:
        data, ctype, ext = _read_upload(file)
        filename = Path(file.filename or f"upload{ext}").name[:120]
        source = {"kind": "video" if ctype in VIDEO_TYPES else "image", "filename": filename}

    res = _ai(ai_client.detect, data, filename, ctype,
              [{"id": s.id, "code": s.code, "polygon": s.polygon} for s in spaces], method)

    by_id = {s.id: s for s in spaces}
    per_space = [{"space_id": r["id"], "code": r["code"], "occupied": r["occupied"], "score": r["score"]}
                 for r in res["spaces"]]
    if res.get("source", {}).get("kind") == "video":  # frames analysed, time of the shown frame
        source |= res["source"]
    results = {"source": source, "model": res["model"], "image_size": res.get("image_size"), "spaces": per_space}
    for k in ("timeline", "vehicles_detected"):
        if k in res:
            results[k] = res[k]
    if labels is not None:
        scored = [(p["occupied"], labels[p["code"]]) for p in per_space if labels.get(p["code"]) is not None]
        results["agreement"] = {"agree": sum(int(o == bool(lab)) for o, lab in scored), "labelled": len(scored),
                                "reference": "official PKLot annotation"}

    changes = 0
    if apply_to_spaces:
        for p in per_space:
            sp = by_id.get(p["space_id"])
            new = SpaceStatus.OCCUPIED if p["occupied"] else SpaceStatus.FREE
            if sp is not None and sp.status != new:
                sp.status = new
                changes += 1
        db.add(OccupancyRecord(location_id=loc.id, recorded_at=datetime.now(UTC), occupied_count=res["occupied"],
                               total_count=res["total_spaces"], source=OccupancySource.AI_DETECTION))
    results["applied_to_spaces"] = apply_to_spaces
    results["status_changes"] = changes

    annotated = base64.b64decode(res["annotated_jpeg_b64"])
    run = DetectionRun(
        location_id=loc.id, created_by=admin.id, mode=DetectionMode.REAL, method=method,
        model_name=res["model"]["name"], model_version=res["model"].get("version"),
        total_spaces=res["total_spaces"], occupied_count=res["occupied"], free_count=res["free"],
        occupancy_rate=res["occupancy_rate"], inference_ms=res.get("inference_ms"),
        source_image_path=_save_media(data, ext), annotated_image_path=_save_media(annotated, ".jpg"),
        results=results,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return DetectionRunOut(**_summary(run, loc.name), results=run.results, created_by=run.created_by)


@router.get("/detections", response_model=Page[DetectionRunSummary])
def list_detections(
    _: AdminUser,
    db: DbSession,
    location_id: int | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Admin: stored detection runs, newest first; filter by location; paginated."""
    stmt = select(DetectionRun, ParkingLocation.name).outerjoin(ParkingLocation,
                                                                 ParkingLocation.id == DetectionRun.location_id)
    if location_id is not None:
        stmt = stmt.where(DetectionRun.location_id == location_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(DetectionRun.created_at.desc(), DetectionRun.id.desc())
                      .limit(limit).offset(offset)).all()
    return Page(items=[DetectionRunSummary(**_summary(run, name)) for run, name in rows],
                total=total, limit=limit, offset=offset)


def _get_run(db, run_id: int) -> DetectionRun:
    run = db.get(DetectionRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Detection run not found")
    return run


@router.get("/detections/{run_id}", response_model=DetectionRunOut)
def get_detection(run_id: int, _: AdminUser, db: DbSession):
    """Admin: one detection run with its per-space results."""
    run = _get_run(db, run_id)
    loc = db.get(ParkingLocation, run.location_id) if run.location_id else None
    return DetectionRunOut(**_summary(run, loc.name if loc else None), results=run.results,
                           created_by=run.created_by)


@router.get("/detections/{run_id}/image")
def detection_image(run_id: int, _: AdminUser, db: DbSession,
                    kind: str = Query(default="annotated", pattern="^(annotated|source)$")):
    """Admin: the annotated image of a run (`kind=annotated`) or the analysed source image (`kind=source`)."""
    run = _get_run(db, run_id)
    rel = run.annotated_image_path if kind == "annotated" else run.source_image_path
    root = get_settings().media_dir.resolve()
    path = (root / rel).resolve() if rel else None
    if path is None or root not in path.parents or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Image not available")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})
