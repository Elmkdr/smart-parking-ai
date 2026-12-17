"""Draw the detection result on the image.

Occupied and free differ by colour *and* by mark (filled outline + cross for
occupied, outline only for free), so the result is readable without colour.
"""
from __future__ import annotations

import cv2
import numpy as np

FREE = (80, 175, 40)       # BGR green
OCCUPIED = (60, 60, 220)   # BGR red
VEHICLE = (0, 200, 255)    # BGR amber, YOLO boxes
INK = (255, 255, 255)
BANNER = (60, 33, 15)      # dark blue


def draw(image_bgr: np.ndarray, quads_px: list[np.ndarray], occupied: list[bool], codes: list[str],
         title: str, vehicles: np.ndarray | None = None) -> np.ndarray:
    img = image_bgr.copy()
    scale = max(img.shape[1] / 1280, 0.5)
    lw = max(1, round(2 * scale))
    overlay = img.copy()
    for q, occ in zip(quads_px, occupied):
        pts = np.round(q).astype(np.int32)
        if occ:
            cv2.fillPoly(overlay, [pts], OCCUPIED)
    img = cv2.addWeighted(overlay, 0.35, img, 0.65, 0)
    if vehicles is not None:
        for x0, y0, x1, y1, *_ in vehicles:
            cv2.rectangle(img, (int(x0), int(y0)), (int(x1), int(y1)), VEHICLE, max(1, lw - 1))
    for q, occ, code in zip(quads_px, occupied, codes):
        pts = np.round(q).astype(np.int32)
        colour = OCCUPIED if occ else FREE
        cv2.polylines(img, [pts], True, colour, lw, cv2.LINE_AA)
        if occ:  # cross = occupied, independent of colour
            cv2.line(img, tuple(pts[0]), tuple(pts[2]), colour, max(1, lw - 1), cv2.LINE_AA)
            cv2.line(img, tuple(pts[1]), tuple(pts[3]), colour, max(1, lw - 1), cv2.LINE_AA)
        c = pts.mean(0).astype(int)
        fs = 0.38 * scale
        (tw, th), _ = cv2.getTextSize(code, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
        cv2.rectangle(img, (c[0] - tw // 2 - 2, c[1] - th // 2 - 3), (c[0] + tw // 2 + 2, c[1] + th // 2 + 3),
                      colour, -1)
        cv2.putText(img, code, (c[0] - tw // 2, c[1] + th // 2), cv2.FONT_HERSHEY_SIMPLEX, fs, INK, 1, cv2.LINE_AA)
    bh = int(34 * scale)
    cv2.rectangle(img, (0, 0), (img.shape[1], bh), BANNER, -1)
    cv2.putText(img, title, (int(10 * scale), int(bh * 0.68)), cv2.FONT_HERSHEY_SIMPLEX, 0.6 * scale, INK,
                max(1, round(scale)), cv2.LINE_AA)
    return img
