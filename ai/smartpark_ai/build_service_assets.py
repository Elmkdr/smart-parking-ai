"""Build the AI service's camera layouts and sample images from PKLot.

    python -m smartpark_ai.build_service_assets --per-weather 2

For each PKLot camera (UFPR04, UFPR05, PUCPR):
* layout  — the space outlines of the camera's most frequent position (UFPR04's
  camera was moved between periods; the other two never moved);
* samples — real images from *test* days only, taken with that same camera
  position, with their official labels so the UI can show the agreement.
Writes ai/service/assets/{layouts/<camera>.json, samples/<camera>/<stem>.jpg, samples/index.json}.
"""
from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

import pandas as pd

from . import config as C
from .evaluate_detection import LOTS, day_splits
from .inference.pklot_layout import PKLOT_SIZE, parse_xml, signature

ASSETS = C.AI_ROOT / "service" / "assets"
CAMERA_INFO = {  # public facts from the PKLot paper (Almeida et al., 2015)
    "UFPR04": {"name": "UFPR04 — 4th floor view", "site": "Federal University of Paraná, Curitiba (Brazil)"},
    "UFPR05": {"name": "UFPR05 — 5th floor view", "site": "Federal University of Paraná, Curitiba (Brazil)"},
    "PUCPR": {"name": "PUCPR — 10th floor view", "site": "Pontifical Catholic University of Paraná, Curitiba (Brazil)"},
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-weather", type=int, default=2)
    args = ap.parse_args(argv)
    full = pd.read_csv(C.FULL_MANIFEST)
    full = full[full.has_image == 1].merge(day_splits(), on=["lot", "date"])
    (ASSETS / "layouts").mkdir(parents=True, exist_ok=True)
    samples_dir = ASSETS / "samples"
    if samples_dir.exists():
        shutil.rmtree(samples_dir)
    samples_dir.mkdir(parents=True)
    index = []
    for lot in LOTS:
        f = full[full.lot == lot].copy()
        f["path"] = [C.PKLOT_FULL_DIR / r.lot / r.weather / r.date / r.stem for r in f.itertuples()]
        sigs = {p: signature(parse_xml(Path(f"{p}.xml"))) for p in f.path}
        counts = Counter(sigs.values())
        main_sig, n_main = counts.most_common(1)[0]
        ref = next(p for p, s in sigs.items() if s == main_sig)
        spaces = parse_xml(Path(f"{ref}.xml"))
        layout = {
            "camera_id": f"pklot-{lot.lower()}", "lot": lot, "dataset": "PKLot", **CAMERA_INFO[lot],
            "image_size": list(PKLOT_SIZE), "positions_in_dataset": len(counts),
            "images_with_this_position": n_main, "images_total": len(f),
            "spaces": [{"code": f"S{s['id']:03d}", "source_id": s["id"], "polygon": s["polygon"]} for s in spaces],
        }
        (ASSETS / "layouts" / f"{layout['camera_id']}.json").write_text(json.dumps(layout))
        # samples: test days, same camera position, spread over weather
        f["same_position"] = [sigs[p] == main_sig for p in f.path]
        cand = f[(f.split == "test") & f.same_position].sample(frac=1, random_state=C.SEED)
        picked = cand.groupby("weather").head(args.per_weather).sort_values(["weather", "date", "time"])
        (samples_dir / layout["camera_id"]).mkdir()
        for r in picked.itertuples():
            shutil.copyfile(f"{r.path}.jpg", samples_dir / layout["camera_id"] / f"{r.stem}.jpg")
            labels = {f"S{s['id']:03d}": s["label"] for s in parse_xml(Path(f"{r.path}.xml"))}
            index.append({"id": f"{layout['camera_id']}/{r.stem}", "camera_id": layout["camera_id"],
                          "file": f"{layout['camera_id']}/{r.stem}.jpg", "weather": r.weather,
                          "taken_at": f"{r.date} {r.time}", "split": "test", "labels": labels})
        print(f"{lot}: {len(spaces)} spaces, {len(counts)} camera position(s), main used by {n_main}/{len(f)} images, "
              f"{len(picked)} test-day samples")
    (samples_dir / "index.json").write_text(json.dumps(index, indent=1))


if __name__ == "__main__":
    main()
