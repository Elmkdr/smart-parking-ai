"""Package the Phase 5 classifier for the detection service.

    python -m smartpark_ai.export_classifier [--run main_mobilenet_v3_small] [--out models]

Reads the best (validation-F1) checkpoint of a training run, keeps only plain
values (weights, architecture name, input size, epoch) so that the service can
load it with torch.load(weights_only=True), checks that the tensors are
unchanged, and writes the model card with the measured test metrics of
`evaluate.py` (reports/phase5/results/<run>/metrics.json). Nothing is typed by hand.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import torch

from . import config as C

NAMES = {"mobilenet_v3_small": "MobileNetV3-Small", "malexnet": "mAlexNet"}


def export(run: str, out: Path) -> dict:
    src = C.REPORTS / "phase5" / "runs" / run / "best.pt"  # our own file, written by train.py
    ck = torch.load(src, map_location="cpu", weights_only=False)
    clean = {"model": ck["model"], "model_name": str(ck["model_name"]), "size": int(ck["size"]),
             "epoch": int(ck["epoch"])}
    out.mkdir(parents=True, exist_ok=True)
    stem = f"occupancy_{clean['model_name']}"
    p = out / f"{stem}.pt"
    torch.save(clean, p)
    back = torch.load(p, map_location="cpu", weights_only=True)
    if not all(torch.equal(back["model"][k], ck["model"][k]) for k in ck["model"]):
        raise SystemExit("exported weights differ from the checkpoint")
    t = json.loads((C.REPORTS / "phase5" / "results" / run / "metrics.json").read_text())["test"]
    card = {
        "name": f"{NAMES.get(clean['model_name'], clean['model_name'])} occupancy classifier",
        "architecture": clean["model_name"], "input_size": clean["size"],
        "version": "phase5-ep%d" % (clean["epoch"] + 1),
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "source_run": f"reports/phase5/runs/{run}",
        "selected_on": "validation F1 (epoch %d)" % (clean["epoch"] + 1),
        "trained_on": "40,000 balanced patches (CNR-EXT + PKLot training days)",
        "test_metrics_patches": {k: {x: t[k][x] for x in ("n", "accuracy", "precision", "recall", "f1")}
                                 for k in ("combined", "test_cnr_ext", "test_pklot")},
        "positive_class": "occupied",
    }
    (out / f"{stem}.json").write_text(json.dumps(card, indent=2))
    return card


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", default="main_mobilenet_v3_small")
    ap.add_argument("--out", default=str(C.AI_ROOT / "models"))
    a = ap.parse_args()
    card = export(a.run, Path(a.out))
    print(f"{card['name']} {card['version']}: test F1 {card['test_metrics_patches']['combined']['f1']:.4f} -> {a.out}")


if __name__ == "__main__":
    main()
