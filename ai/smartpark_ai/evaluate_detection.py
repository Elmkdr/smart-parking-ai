"""Phase 6 — end-to-end evaluation of space-level detection on whole PKLot images.

    python -m smartpark_ai.evaluate_detection --val-per-lot 40 --test-per-lot 120

Uses the Phase 4 day split: a full image belongs to the split of its (lot, day).
1. Validation days only: choose the YOLO configuration (weights, input size,
   confidence, minimum coverage) by space-level F1. The classifier has no
   parameter to tune here (threshold 0.5, as trained).
2. Test days, once: both methods on the same images, scored against the
   official XML labels. Spaces without a label (PUCPR) are ignored.
Writes reports/phase6/: detection_metrics.json, test_predictions.csv.gz,
yolo_validation_grid.csv and example annotated images.
"""
from __future__ import annotations

import argparse
import itertools
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from . import config as C
from .inference.classifier import OccupancyClassifier
from .inference.geometry import crop_quad, to_pixels
from .inference.pipeline import detect
from .inference.pklot_layout import parse_xml
from .inference.vehicles import VehicleDetector, coverage
from .train import metrics

OUT = C.REPORTS / "phase6"
MODELS = C.AI_ROOT / "models"
LOTS = ("UFPR04", "UFPR05", "PUCPR")
YOLO_WEIGHTS = ("yolo11n.pt", "yolo11s.pt")
YOLO_SIZES = (640, 1280)
CONFS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5)
COVERAGES = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6)


def day_splits() -> pd.DataFrame:
    """(lot, date) -> split, derived from the Phase 4 patch split (one split per day, checked)."""
    s = pd.read_csv(C.PROCESSED / "splits_all.csv.gz")
    m = pd.read_csv(C.MANIFEST, usecols=["uid", "dataset", "lot", "date"])
    d = m[m.dataset == "pklot"].merge(s, on="uid")
    d = d[d.split.isin(["train", "val", "test"])][["lot", "date", "split"]].drop_duplicates()  # not excluded rows
    if d.duplicated(["lot", "date"]).any():
        raise SystemExit("a PKLot day appears in more than one split")
    return d


def sample_images(split: str, per_lot: int, seed: int = C.SEED) -> pd.DataFrame:
    full = pd.read_csv(C.FULL_MANIFEST)
    full = full[full.has_image == 1].merge(day_splits(), on=["lot", "date"])
    full = full[full.split == split]
    parts = []
    for lot in LOTS:
        f = full[full.lot == lot]
        # spread over weather: equal share per weather, capped by availability
        k = max(1, per_lot // f.weather.nunique())
        parts.append(f.sample(frac=1, random_state=seed).groupby("weather").head(k))
    out = pd.concat(parts).reset_index(drop=True)
    out["path"] = [str(C.PKLOT_FULL_DIR / r.lot / r.weather / r.date / r.stem) for r in out.itertuples()]
    return out


def load(row) -> tuple[np.ndarray, list[dict]]:
    img = cv2.imread(row.path + ".jpg")
    if img is None:
        raise IOError(f"cannot read {row.path}.jpg")
    return img, parse_xml(Path(row.path + ".xml"))


def yolo_boxes(images: pd.DataFrame, weights: str, imgsz: int) -> list[tuple[np.ndarray, list[dict], np.ndarray]]:
    det = VehicleDetector(MODELS / weights, imgsz=imgsz, conf=min(CONFS))
    out, t = [], []
    for r in images.itertuples():
        img, spaces = load(r)
        t0 = time.perf_counter()
        boxes = det.detect(img)
        t.append(time.perf_counter() - t0)
        out.append((img.shape, spaces, boxes))
    return out, float(np.median(t) * 1000)


def tune_yolo(val: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    rows = []
    for weights, imgsz in itertools.product(YOLO_WEIGHTS, YOLO_SIZES):
        cached, ms = yolo_boxes(val, weights, imgsz)
        print(f"  val {weights} @{imgsz}: {len(cached)} images, median {ms:.0f} ms/image", flush=True)
        for conf in CONFS:
            per = []
            for shape, spaces, boxes in cached:
                b = boxes[boxes[:, 4] >= conf]
                quads = [to_pixels(s["polygon"], shape[1], shape[0]) for s in spaces]
                per.append((coverage(quads, b), [s["label"] for s in spaces]))
            for cov in COVERAGES:
                y, p = [], []
                for cv, labels in per:
                    for c, lab in zip(cv, labels):
                        if lab is not None:
                            y.append(lab)
                            p.append(int(c >= cov))
                m = metrics(y, p)
                rows.append({"weights": weights, "imgsz": imgsz, "conf": conf, "min_coverage": cov,
                             "f1": m["f1"], "accuracy": m["accuracy"], "precision": m["precision"],
                             "recall": m["recall"], "median_ms": ms})
    grid = pd.DataFrame(rows)
    # best F1; ties -> the faster configuration
    best = grid.sort_values(["f1", "median_ms"], ascending=[False, True]).iloc[0]
    return {k: (v.item() if hasattr(v, "item") else v) for k, v in best.items()}, grid


def score(df: pd.DataFrame) -> dict:
    d = df[df.label.notna()]
    out = {"spaces": metrics(d.label.astype(int).tolist(), d.pred.astype(int).tolist())}
    img = d.groupby("image").agg(true_occ=("label", "sum"), pred_occ=("pred", "sum"), n=("label", "size"))
    out["images"] = int(len(img))
    out["count_mae"] = float((img.true_occ - img.pred_occ).abs().mean())
    out["occupancy_pct_mae"] = float(((img.true_occ - img.pred_occ).abs() / img.n).mean() * 100)
    out["images_exact_count"] = float((img.true_occ == img.pred_occ).mean())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--val-per-lot", type=int, default=40)
    ap.add_argument("--test-per-lot", type=int, default=120)
    ap.add_argument("--threads", type=int, default=3)
    args = ap.parse_args(argv)
    import torch
    torch.set_num_threads(args.threads)
    OUT.mkdir(parents=True, exist_ok=True)

    val, test = sample_images("val", args.val_per_lot), sample_images("test", args.test_per_lot)
    assert not set(val.date + val.lot) & set(test.date + test.lot), "val and test share a day"
    print(f"validation images: {len(val)}, test images: {len(test)}", flush=True)

    print("1) choosing the YOLO configuration on validation days", flush=True)
    best, grid = tune_yolo(val)
    grid.to_csv(OUT / "yolo_validation_grid.csv", index=False)
    print(f"  chosen: {best}", flush=True)

    print("2) test days, both methods", flush=True)
    clf = OccupancyClassifier(MODELS / "occupancy_mobilenet_v3_small.pt",
                              MODELS / "occupancy_mobilenet_v3_small.json", threads=args.threads)
    det = VehicleDetector(MODELS / best["weights"], imgsz=int(best["imgsz"]), conf=float(best["conf"]),
                          min_coverage=float(best["min_coverage"]))
    rows, times = [], {"classifier": [], "yolo": []}
    examples = {}
    for i, r in enumerate(test.itertuples()):
        img, spaces = load(r)
        for method in ("classifier", "yolo"):
            res = detect(img, [{"id": s["id"], "code": str(s["id"]), "polygon": s["polygon"]} for s in spaces],
                         method, classifier=clf, detector=det, annotate=(r.lot, r.weather) not in examples)
            times[method].append(res["inference_ms"])
            for s, o in zip(spaces, res["spaces"]):
                rows.append({"image": r.stem, "lot": r.lot, "weather": r.weather, "date": r.date, "method": method,
                             "space": s["id"], "label": s["label"], "pred": int(o["occupied"]), "score": o["score"]})
            if "annotated" in res:
                cv2.imwrite(str(OUT / f"example_{r.lot}_{r.weather}_{method}.jpg"), res["annotated"],
                            [cv2.IMWRITE_JPEG_QUALITY, 85])
        examples[(r.lot, r.weather)] = True
        if (i + 1) % 30 == 0:
            print(f"  {i + 1}/{len(test)} images", flush=True)
    pred = pd.DataFrame(rows)
    pred.to_csv(OUT / "test_predictions.csv.gz", index=False)

    result = {"protocol": {"val_images": len(val), "test_images": len(test), "lots": LOTS,
                           "val_days": sorted(set(val.lot + " " + val.date)),
                           "test_days": sorted(set(test.lot + " " + test.date)),
                           "unlabelled_spaces_ignored": int(pred[(pred.method == "classifier")].label.isna().sum())},
              "yolo_selected_on_validation": best, "methods": {}}
    for method in ("classifier", "yolo"):
        d = pred[pred.method == method]
        result["methods"][method] = {
            "overall": score(d),
            "by_lot": {lot: score(d[d.lot == lot]) for lot in LOTS},
            "by_weather": {w: score(d[d.weather == w]) for w in sorted(d.weather.unique())},
            "median_ms_per_image": float(np.median(times[method])),
            "p95_ms_per_image": float(np.percentile(times[method], 95)),
        }
    (OUT / "detection_metrics.json").write_text(json.dumps(result, indent=2))
    for m, v in result["methods"].items():
        print(m, json.dumps(v["overall"]), f"{v['median_ms_per_image']:.0f} ms/image")


if __name__ == "__main__":
    main()
