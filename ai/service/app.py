"""Smart Parking AI — AI service: detection and forecasting (separate process from the web backend).

    cd ai && .venv/Scripts/python -m uvicorn service.app:app --host 127.0.0.1 --port 8001

Internal API for the backend, protected by the X-API-Key header:
  GET  /health                     liveness (no key, no details)
  GET  /info                       models, measured metrics, YOLO configuration
  GET  /cameras, /cameras/{id}     PKLot camera layouts (space outlines)
  GET  /samples, /samples/{file}   real test-day sample images (+ official labels)
  POST /detect                     image or video + space outlines -> occupancy
  GET  /forecast/info              deployed occupancy forecaster: card + measured test errors
  GET  /forecast/{series}?date=    predicted occupied share per 30-minute slot for that day
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import tempfile
import threading
from contextlib import asynccontextmanager
from datetime import date as Date
from pathlib import Path

import cv2
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

from smartpark_ai.forecast.models import Forecaster
from smartpark_ai.inference.classifier import OccupancyClassifier
from smartpark_ai.inference.pipeline import METHODS, decode_image, detect

from .settings import ASSETS, MODELS, Settings

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/bmp"}
VIDEO_TYPES = {"video/mp4", "video/x-msvideo", "video/avi", "video/quicktime", "video/webm"}
MAX_SPACES = 500


class State:
    settings: Settings
    classifier: OccupancyClassifier | None = None
    detector = None
    forecaster: Forecaster | None = None
    lock = threading.Lock()  # one inference at a time: bounded RAM on a small machine


state = State()


@asynccontextmanager
async def lifespan(app: FastAPI):
    state.settings = Settings.load()
    for f in (state.settings.classifier_path, state.settings.classifier_card):
        if not f.exists():
            raise RuntimeError(
                f"occupancy classifier file missing: {f}. Restore it from the committed Phase 5 checkpoint "
                "with `python -m smartpark_ai.export_classifier` (from ai/), or retrain (see README).")
    state.classifier = OccupancyClassifier(state.settings.classifier_path, state.settings.classifier_card,
                                           threads=state.settings.threads)
    if (MODELS / "forecaster.json").exists():
        state.forecaster = Forecaster(MODELS)
    yield


app = FastAPI(
    title="Smart Parking AI — AI service", version="1.0", lifespan=lifespan, docs_url="/docs", redoc_url=None,
    description=("Internal API used by the backend (not exposed to browsers): parking-space occupancy detection "
                 "(trained classifier or pretrained YOLO) and occupancy forecasts. Every endpoint except "
                 "/health requires the `X-API-Key` header (shared secret, `AI_SERVICE_API_KEY`)."))


def require_key(x_api_key: str | None = Header(default=None)):
    if not x_api_key or not secrets.compare_digest(x_api_key, state.settings.api_key):
        raise HTTPException(401, "invalid or missing API key")


def get_detector():
    """YOLO is loaded on first use only (it is the optional second method)."""
    if state.detector is None:
        from smartpark_ai.inference.vehicles import VehicleDetector
        y = state.settings.yolo
        state.detector = VehicleDetector(MODELS / y["weights"], imgsz=int(y["imgsz"]), conf=float(y["conf"]),
                                         min_coverage=float(y["min_coverage"]))
    return state.detector


def _cameras() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text()) for p in sorted((ASSETS / "layouts").glob("*.json"))}


def _samples() -> list[dict]:
    p = ASSETS / "samples" / "index.json"
    return json.loads(p.read_text()) if p.exists() else []


@app.get("/health")
def health():
    """Liveness probe (no key, no details)."""
    return {"status": "ok"}


@app.get("/info", dependencies=[Depends(require_key)])
def info():
    """Loaded models, their measured test metrics, the YOLO configuration chosen on validation days, the Phase 6 end-to-end evaluation, and upload limits."""
    clf = state.classifier
    phase6 = MODELS / "detection_metrics_summary.json"
    return {
        "classifier": {"loaded": clf is not None, "architecture": clf.model_name, "version": clf.version,
                       "input_size": clf.size, "card": clf.card, "trained_by_us": True},
        "yolo": {**state.settings.yolo, "loaded": state.detector is not None,
                 "available": (MODELS / state.settings.yolo["weights"]).exists(), "trained_by_us": False,
                 "note": "COCO-pretrained Ultralytics YOLO11 (AGPL-3.0), not trained on parking data by us"},
        "end_to_end_evaluation": json.loads(phase6.read_text()) if phase6.exists() else None,
        "methods": list(METHODS),
        "limits": {"max_image_mb": state.settings.max_image_mb, "max_video_mb": state.settings.max_video_mb,
                   "max_spaces": MAX_SPACES},
    }


@app.get("/cameras", dependencies=[Depends(require_key)])
def cameras():
    """PKLot camera layouts known to the service (without the space outlines)."""
    return [{k: v for k, v in c.items() if k != "spaces"} | {"spaces": len(c["spaces"])} for c in _cameras().values()]


@app.get("/cameras/{camera_id}", dependencies=[Depends(require_key)])
def camera(camera_id: str):
    """One camera layout: every space with its code and outline (polygon normalised to [0, 1], from the official PKLot annotation)."""
    c = _cameras().get(camera_id)
    if c is None:
        raise HTTPException(404, "unknown camera")
    return c


@app.get("/samples", dependencies=[Depends(require_key)])
def samples(camera_id: str | None = None):
    """Real sample images from test days (never used for training), with their official per-space labels."""
    return [s for s in _samples() if camera_id is None or s["camera_id"] == camera_id]


@app.get("/samples/{camera_id}/{name}", dependencies=[Depends(require_key)])
def sample_file(camera_id: str, name: str):
    """One sample image (JPEG). Only files listed by GET /samples are served."""
    known = {s["file"] for s in _samples()}
    rel = f"{camera_id}/{name}"
    if rel not in known:  # whitelist: no path traversal possible
        raise HTTPException(404, "unknown sample")
    return FileResponse(ASSETS / "samples" / rel, media_type="image/jpeg")


def _parse_spaces(raw: str) -> list[dict]:
    try:
        spaces = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(422, "spaces must be a JSON list")
    if not isinstance(spaces, list) or not spaces:
        raise HTTPException(422, "spaces must be a non-empty JSON list")
    if len(spaces) > MAX_SPACES:
        raise HTTPException(422, f"at most {MAX_SPACES} spaces")
    for s in spaces:
        if not isinstance(s, dict) or not isinstance(s.get("polygon"), list):
            raise HTTPException(422, "each space needs a polygon: [[x, y], ...] normalised to [0, 1]")
    return spaces


def _jpeg_b64(img) -> str:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return base64.b64encode(buf.tobytes()).decode()


def _run(img, spaces, method):
    try:
        with state.lock:
            return detect(img, spaces, method, classifier=state.classifier,
                          detector=get_detector() if method == "yolo" else None)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except FileNotFoundError as e:
        raise HTTPException(503, str(e))


def _read_limited(file: UploadFile, limit_mb: float) -> bytes:
    data = file.file.read(int(limit_mb * 1024 * 1024) + 1)
    if len(data) > limit_mb * 1024 * 1024:
        raise HTTPException(413, f"file larger than {limit_mb:g} MB")
    if not data:
        raise HTTPException(422, "empty file")
    return data


def _video_frames(data: bytes, n: int):
    """Evenly spaced frames of an uploaded video: [(seconds, frame)]."""
    fd, path = tempfile.mkstemp(suffix=".video")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        cap = cv2.VideoCapture(path)
        try:
            total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            if total <= 0:
                raise HTTPException(422, "the file is not a readable video")
            k = min(n, total)  # short clip: every frame
            idx = sorted({round(i * (total - 1) / max(k - 1, 1)) for i in range(k)})
            frames = []
            for i in idx:
                cap.set(cv2.CAP_PROP_POS_FRAMES, i)
                ok, frame = cap.read()
                if ok:
                    frames.append((round(i / fps, 2), frame))
            if not frames:
                raise HTTPException(422, "no frame could be decoded from the video")
            return frames
        finally:
            cap.release()
    finally:
        os.remove(path)


@app.post("/detect", dependencies=[Depends(require_key)])
def detect_endpoint(file: UploadFile = File(...), spaces: str = Form(...), method: str = Form("classifier")):
    """Measure the occupancy of the given spaces in an image or a video (multipart form).

    `spaces` = JSON list of {id, code, polygon}, polygons normalised to [0, 1] (at most 500). `method` = `classifier` (each space is cropped and classified by the MobileNetV3-Small trained in this project) or `yolo` (COCO-pretrained YOLO11 vehicles; a space is occupied when a vehicle box covers enough of it). Returns the counts, occupancy rate, per-space result and score, inference time and the annotated image (base64 JPEG). For a video, evenly spaced frames are analysed: `timeline` gives each frame's counts and the result is the last frame.
    """
    if method not in METHODS:
        raise HTTPException(422, f"method must be one of {list(METHODS)}")
    space_list = _parse_spaces(spaces)
    ctype = (file.content_type or "").lower()
    if ctype in VIDEO_TYPES:
        frames = _video_frames(_read_limited(file, state.settings.max_video_mb), state.settings.video_frames)
        timeline, last = [], None
        for t, frame in frames:
            last = _run(frame, space_list, method)
            timeline.append({"t_seconds": t, "occupied": last["occupied"], "free": last["free"],
                             "occupancy_rate": last["occupancy_rate"]})
        last["annotated_jpeg_b64"] = _jpeg_b64(last.pop("annotated"))
        last["source"] = {"kind": "video", "frames_analysed": len(timeline), "result_frame_t_seconds": t}
        last["timeline"] = timeline
        return last
    if ctype and ctype not in IMAGE_TYPES:
        raise HTTPException(415, "upload a JPEG, PNG, WebP or BMP image, or an MP4/AVI/MOV/WebM video")
    try:
        img = decode_image(_read_limited(file, state.settings.max_image_mb))
    except ValueError as e:
        raise HTTPException(422, str(e))
    res = _run(img, space_list, method)
    res["annotated_jpeg_b64"] = _jpeg_b64(res.pop("annotated"))
    res["source"] = {"kind": "image"}
    return res


def get_forecaster() -> Forecaster:
    if state.forecaster is None:
        raise HTTPException(503, "occupancy forecaster not trained (run smartpark_ai.forecast.train_forecast)")
    return state.forecaster


FORECAST_CARD_KEYS = ("name", "kind", "version", "slot_minutes", "features", "series", "trained_on",
                      "valid_hours", "data_period", "chosen_on_validation", "test")


@app.get("/forecast/info", dependencies=[Depends(require_key)])
def forecast_info():
    """The deployed occupancy forecaster: data period and predicted hours per car park, the validation scores used to choose it, and its measured test errors."""
    fc = get_forecaster()
    ev = MODELS / "forecast_metrics_summary.json"
    return {k: fc.card.get(k) for k in FORECAST_CARD_KEYS} | {
        "trained_by_us": True, "evaluation": json.loads(ev.read_text(encoding="utf-8")) if ev.exists() else None}


@app.get("/forecast/{series}", dependencies=[Depends(require_key)])
def forecast(series: str, date: Date):
    """Predicted occupied share of a recorded car park (`series`) for every 30 minutes of `date` (YYYY-MM-DD), within the hours observed on at least half of the recorded days."""
    fc = get_forecaster()
    if series not in fc.series:
        raise HTTPException(404, "no forecast for this car park")
    return {"series": series, "date": date.isoformat(), "day_type": "weekend" if date.weekday() >= 5 else "weekday",
            "model": fc.card["kind"], "model_version": fc.version, "slot_minutes": fc.card["slot_minutes"],
            "points": fc.predict_day(series, date)}
