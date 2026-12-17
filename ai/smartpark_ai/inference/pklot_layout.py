"""Read the official PKLot XML annotation of a full image.

Each <space> has an id, an `occupied` attribute ("1", "0" or missing: PUCPR has
spaces annotated without a value — those are kept as label None and must be
ignored when scoring, never counted as free) and a <rotatedRect>.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from .geometry import normalise, rect_to_quad_px

PKLOT_SIZE = (1280, 720)  # width, height of every PKLot full image


def parse_xml(path: Path, size: tuple[int, int] = PKLOT_SIZE) -> list[dict]:
    spaces = []
    for sp in ET.parse(path).getroot().findall("space"):
        rr = sp.find("rotatedRect")
        if rr is None:
            continue
        c, s = rr.find("center"), rr.find("size")
        quad = rect_to_quad_px(float(c.get("x")), float(c.get("y")), float(s.get("w")), float(s.get("h")),
                               float(rr.find("angle").get("d")))
        occ = sp.get("occupied")
        spaces.append({"id": int(sp.get("id")), "polygon": normalise(quad, *size),
                       "label": int(occ) if occ in ("0", "1") else None})
    return sorted(spaces, key=lambda s: s["id"])


def signature(spaces: list[dict]) -> tuple:
    """Hashable geometry of a layout (rounded to ~1 px), to group images by camera position."""
    return tuple((s["id"], *(round(v * 1280) if i % 2 == 0 else round(v * 720)
                             for i, v in enumerate(c for p in s["polygon"] for c in p))) for s in spaces)
