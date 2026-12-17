"""Second method: a COCO-pretrained YOLO detector (Ultralytics), *not trained by us*.

Vehicles are detected in the whole image; a space is occupied when the vehicle
box that covers it most covers at least `min_coverage` of the space's area. The
thresholds are chosen on validation days only (see evaluate_detection.py).

Ultralytics is AGPL-3.0; its anonymous usage analytics are switched off here
before the library is used, so no data leaves the machine.
"""
from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np

VEHICLE_CLASSES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}  # COCO ids


def _ultralytics():
    os.environ.setdefault("YOLO_OFFLINE", "1")
    from ultralytics import YOLO, settings
    if settings.get("sync", False):
        settings.update({"sync": False})
    return YOLO


class VehicleDetector:
    def __init__(self, weights: Path, imgsz: int = 640, conf: float = 0.25, min_coverage: float = 0.3,
                 device: str = "cpu"):
        if not Path(weights).exists():
            raise FileNotFoundError(
                f"YOLO weights not found: {weights}. Download them into ai/models/ from "
                f"https://github.com/ultralytics/assets/releases/download/v8.4.0/{Path(weights).name}")
        self.model = _ultralytics()(str(weights))
        self.weights = Path(weights).name
        self.imgsz, self.conf, self.min_coverage, self.device = imgsz, conf, min_coverage, device

    def detect(self, image_bgr: np.ndarray, conf: float | None = None) -> np.ndarray:
        """Vehicle boxes as an (n, 6) array: x1, y1, x2, y2 (pixels), confidence, class id."""
        r = self.model.predict(image_bgr, imgsz=self.imgsz, conf=self.conf if conf is None else conf,
                               classes=list(VEHICLE_CLASSES), device=self.device, verbose=False)[0]
        b = r.boxes
        if b is None or len(b) == 0:
            return np.zeros((0, 6), dtype=np.float32)
        return np.hstack([b.xyxy.numpy(), b.conf.numpy()[:, None], b.cls.numpy()[:, None]]).astype(np.float32)


def coverage(quads_px: list[np.ndarray], boxes: np.ndarray) -> np.ndarray:
    """For each space: the largest fraction of its area covered by one vehicle box."""
    out = np.zeros(len(quads_px), dtype=np.float32)
    for i, q in enumerate(quads_px):
        # intersectConvexConvex needs a convex outline: hand-drawn quads may not be
        poly = cv2.convexHull(np.asarray(q, dtype=np.float32)).reshape(-1, 2)
        area = abs(cv2.contourArea(poly))
        if area <= 0 or len(boxes) == 0:
            continue
        x0, y0 = poly.min(0)
        x1, y1 = poly.max(0)
        best = 0.0
        for bx0, by0, bx1, by1 in boxes[:, :4]:
            if bx1 <= x0 or bx0 >= x1 or by1 <= y0 or by0 >= y1:
                continue
            rect = np.array([[bx0, by0], [bx1, by0], [bx1, by1], [bx0, by1]], dtype=np.float32)
            inter, _ = cv2.intersectConvexConvex(poly, rect)
            best = max(best, inter / area)
        out[i] = min(best, 1.0)
    return out
