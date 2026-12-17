"""Image + space outlines -> per-space occupancy, counts and an annotated image."""
from __future__ import annotations

import time

import cv2
import numpy as np

from .annotate import draw
from .geometry import crop_quad, polygon_to_quad_px, to_pixels
from .vehicles import coverage

METHODS = ("classifier", "yolo")
MAX_SIDE = 4096


def decode_image(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("the file is not a readable image")
    if max(img.shape[:2]) > MAX_SIDE:
        raise ValueError(f"image larger than {MAX_SIDE} px on a side")
    return img


def detect(image_bgr: np.ndarray, spaces: list[dict], method: str, classifier=None, detector=None,
           annotate: bool = True) -> dict:
    """spaces: [{"id", "code", "polygon": normalised points}]. Returns counts and per-space results."""
    if method not in METHODS:
        raise ValueError(f"method must be one of {METHODS}")
    if not spaces:
        raise ValueError("no parking-space outlines given")
    h, w = image_bgr.shape[:2]
    quads = [to_pixels(s["polygon"], w, h) for s in spaces]
    t0 = time.perf_counter()
    vehicles = None
    if method == "classifier":
        if classifier is None:
            raise RuntimeError("classifier not loaded")
        quads = [polygon_to_quad_px(q) for q in quads]
        scores = classifier.predict_proba([crop_quad(image_bgr, q) for q in quads])
        occupied = scores >= 0.5
        model = {"name": classifier.model_name, "version": classifier.version, "trained_by_us": True}
    else:
        if detector is None:
            raise RuntimeError("YOLO detector not loaded")
        vehicles = detector.detect(image_bgr)
        scores = coverage(quads, vehicles)
        occupied = scores >= detector.min_coverage
        model = {"name": detector.weights, "version": f"imgsz{detector.imgsz}-conf{detector.conf}"
                                                     f"-cov{detector.min_coverage}", "trained_by_us": False}
    ms = (time.perf_counter() - t0) * 1000
    n_occ = int(occupied.sum())
    total = len(spaces)
    result = {
        "method": method,
        "model": model,
        "total_spaces": total,
        "occupied": n_occ,
        "free": total - n_occ,
        "occupancy_rate": round(n_occ / total, 4),
        "inference_ms": round(ms, 1),
        "image_size": [w, h],
        "spaces": [{"id": s.get("id"), "code": str(s.get("code", s.get("id"))), "occupied": bool(o),
                    "score": round(float(sc), 4)} for s, o, sc in zip(spaces, occupied, scores)],
    }
    if vehicles is not None:
        result["vehicles_detected"] = int(len(vehicles))
    if annotate:
        label = "MobileNetV3-Small (trained)" if method == "classifier" else "YOLO pretrained (COCO)"
        title = f"{n_occ}/{total} occupied ({100 * n_occ / total:.0f}%)  -  {label}"
        result["annotated"] = draw(image_bgr, quads, list(occupied), [r["code"] for r in result["spaces"]],
                                   title, vehicles)
    return result
