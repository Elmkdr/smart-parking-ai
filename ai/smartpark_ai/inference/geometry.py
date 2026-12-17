"""Parking-space outlines and the patch crop used at inference.

A space is stored as a *quad*: four corners [TL, TR, BR, BL] of the upright
patch, in image coordinates normalised to [0, 1]. Cropping warps that quad to an
upright rectangle, so the classifier sees exactly what it was trained on.

The PKLot rule was measured, not assumed (see reports/phase6): the dataset's own
patches are the rotated rectangle turned upright and, when it is wider than tall,
turned a further 90° so that every patch is portrait. On 1,007 spaces of the
three lots this reproduces the official patch size exactly and its pixels with a
correlation of at least 0.986 (JPEG re-encoding).
"""
from __future__ import annotations

import cv2
import numpy as np

Quad = list[list[float]]  # [[x, y] * 4], normalised


def rect_to_quad_px(cx: float, cy: float, w: float, h: float, angle: float) -> np.ndarray:
    """PKLot rotatedRect -> corners [TL, TR, BR, BL] (pixels) of the portrait patch."""
    if w > h:
        angle, w, h = angle + 90.0, h, w
    # cv2.getRotationMatrix2D(c, angle) maps the original image to the upright one;
    # the patch is the w×h box centred on c there, so map its corners back.
    m = np.vstack([cv2.getRotationMatrix2D((cx, cy), angle, 1.0), [0, 0, 1]])
    inv = np.linalg.inv(m)
    corners = np.array([[cx - w / 2, cy - h / 2, 1], [cx + w / 2, cy - h / 2, 1],
                        [cx + w / 2, cy + h / 2, 1], [cx - w / 2, cy + h / 2, 1]])
    return (inv @ corners.T).T[:, :2]


def polygon_to_quad_px(points) -> np.ndarray:
    """Any polygon (pixels) -> quad. Four points are kept in their given order
    (the first edge is the top of the patch); other shapes use the minimum-area
    rectangle, then the same portrait rule as PKLot."""
    pts = np.asarray(points, dtype=np.float32)
    if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 3:
        raise ValueError("a polygon needs at least three [x, y] points")
    if len(pts) == 4:
        return pts.astype(np.float64)
    (cx, cy), (w, h), a = cv2.minAreaRect(pts)
    return rect_to_quad_px(cx, cy, w, h, a)


def normalise(quad_px: np.ndarray, width: int, height: int) -> Quad:
    return [[round(float(x) / width, 6), round(float(y) / height, 6)] for x, y in quad_px]


def to_pixels(quad: Quad, width: int, height: int) -> np.ndarray:
    q = np.asarray(quad, dtype=np.float64)
    if q.ndim != 2 or q.shape[1] != 2 or len(q) < 3:
        raise ValueError("polygon must be a list of at least three [x, y] points")
    if (q < -0.01).any() or (q > 1.01).any():
        raise ValueError("polygon coordinates must be normalised to [0, 1]")
    return q * [width, height]


def crop_quad(image_bgr: np.ndarray, quad_px: np.ndarray) -> np.ndarray:
    """Warp the quad to an upright patch (BGR). Size = the quad's own edge lengths."""
    tl, tr, br, bl = quad_px.astype(np.float32)
    w = int(round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))))
    h = int(round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))))
    w, h = max(w, 2), max(h, 2)
    dst = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)
    # -0.5 on the target matches getRectSubPix's pixel-centre convention, which
    # produced the PKLot patches (measured: mean difference < 1 grey level)
    m = cv2.getPerspectiveTransform(np.stack([tl, tr, br, bl]), dst - 0.5)
    return cv2.warpPerspective(image_bgr, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
