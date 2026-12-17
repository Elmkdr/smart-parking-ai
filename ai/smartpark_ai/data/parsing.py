"""Parse dataset file names / annotations into normalised metadata.

CNR-EXT patch  : SUNNY/2015-11-22/camera6/S_2015-11-22_12.18_C06_239.jpg
PKLot patch    : PKLot/PKLotSegmented/PUC/Rainy/2012-10-25/Occupied/2012-10-25_19_38_54#050.jpg
PKLot full img : PKLot/PKLot/UFPR04/Rainy/2012-12-21/2012-12-21_18_20_14.(jpg|xml)
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

from ..config import WEATHER

_CNR = re.compile(r"^(SUNNY|OVERCAST|RAINY)/(\d{4}-\d{2}-\d{2})/camera(\d)/[SOR]_(\d{4}-\d{2}-\d{2})_(\d{2})\.(\d{2})_C(\d{2})_(\d+)\.jpg$")
_PK_PATCH = re.compile(
    r"^PKLot/PKLotSegmented/(PUC|UFPR04|UFPR05)/(Sunny|Cloudy|Rainy)/(\d{4}-\d{2}-\d{2})/(Empty|Occupied)/"
    r"(\d{4}-\d{2}-\d{2})_(\d{2})_(\d{2})_(\d{2})#(\d+)\.jpg$"
)
_PK_FULL = re.compile(
    r"^PKLot/PKLot/(PUCPR|UFPR04|UFPR05)/(Sunny|Cloudy|Rainy)/(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})_(\d{2})_(\d{2})_(\d{2})\.(jpg|xml)$"
)
# The segmented and full-image folders name the PUCPR lot differently.
LOT = {"PUC": "PUCPR", "PUCPR": "PUCPR", "UFPR04": "UFPR04", "UFPR05": "UFPR05"}


def parse_cnr(rel: str) -> dict | None:
    """`rel` is relative to PATCHES/ (the form used in LABELS/*.txt)."""
    m = _CNR.match(rel)
    if not m:
        return None
    weather, date, cam, date2, hh, mm, cam2, slot = m.groups()
    if date != date2 or int(cam) != int(cam2):
        return None  # folder and file name disagree: treat as malformed
    return {"dataset": "cnr_ext", "lot": "CNR", "camera": f"camera{int(cam)}", "weather": WEATHER[weather],
            "date": date, "time": f"{hh}:{mm}", "slot": int(slot)}


def parse_pklot_patch(name: str) -> dict | None:
    m = _PK_PATCH.match(name)
    if not m:
        return None
    lot, weather, date, label, date2, hh, mi, ss, slot = m.groups()
    if date != date2:
        return None
    # one fixed camera per PKLot lot, so the lot is also the viewpoint
    return {"dataset": "pklot", "lot": LOT[lot], "camera": LOT[lot], "weather": WEATHER[weather], "date": date,
            "time": f"{hh}:{mi}:{ss}", "slot": int(slot), "label": int(label == "Occupied")}


def parse_pklot_full(name: str) -> dict | None:
    m = _PK_FULL.match(name)
    if not m:
        return None
    lot, weather, date, _, hh, mi, ss, ext = m.groups()
    return {"lot": LOT[lot], "weather": WEATHER[weather], "date": date, "time": f"{hh}:{mi}:{ss}",
            "stem": PurePosixPath(name).stem, "ext": ext}


def summarize_pklot_xml(data: bytes) -> dict:
    """Count spaces / occupied / unlabelled spaces in one PKLot annotation file."""
    root = ET.fromstring(data)
    spaces = root.findall("space")
    occ = [s.get("occupied") for s in spaces]
    return {
        "n_spaces": len(spaces),
        "n_occupied": sum(o == "1" for o in occ),
        "n_free": sum(o == "0" for o in occ),
        "n_unlabelled": sum(o not in ("0", "1") for o in occ),
    }
