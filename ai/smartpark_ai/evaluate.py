"""Evaluate trained runs on the held-out test sets (run once, after training).

    python -m smartpark_ai.evaluate --runs main_malexnet main_mobilenet_v3_small

Loads best.pt (chosen on validation F1 only), predicts every patch of
test_cnr_ext and test_pklot, and writes reports/phase5/results/<run>/:
metrics.json (accuracy, precision, recall, F1, confusion matrix — overall,
per test set, per weather, per camera; CPU latency; model size) and
predictions.csv.gz (one row per test patch, for audit). Positive class =
occupied.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from . import config as C
from .data.dataset import PatchDataset
from .models import build_model, count_parameters
from .train import RUNS, make_loader, metrics, predict

RESULTS = C.REPORTS / "phase5" / "results"
TEST_SETS = ("test_cnr_ext", "test_pklot")


def load_run(run: str):
    ck = torch.load(RUNS / run / "best.pt", weights_only=False)
    model = build_model(ck["model_name"], ck["size"], pretrained=False)
    model.load_state_dict(ck["model"])
    model.eval()
    return model, ck


@torch.no_grad()
def latency(model, ds: PatchDataset, threads: int) -> dict:
    """Measured on real test patches; includes JPEG decode + preprocessing for batch 1."""
    torch.set_num_threads(threads)
    x1 = torch.from_numpy(ds[0][0]).unsqueeze(0)
    for _ in range(10):
        model(x1)
    times = []
    for i in range(200):
        t0 = time.perf_counter()
        model(torch.from_numpy(ds[i % len(ds)][0]).unsqueeze(0))
        times.append(time.perf_counter() - t0)
    xb = torch.from_numpy(np.stack([ds[i][0] for i in range(64)]))
    model(xb)
    t0 = time.perf_counter()
    for _ in range(5):
        model(xb)
    tb = (time.perf_counter() - t0) / 5
    return {"threads": threads, "batch1_ms_median_incl_preprocessing": round(1000 * float(np.median(times)), 2),
            "batch1_ms_p95_incl_preprocessing": round(1000 * float(np.percentile(times, 95)), 2),
            "batch64_patches_per_s_model_only": round(64 / tb, 1)}


def breakdown(df: pd.DataFrame, key: str) -> dict:
    return {str(k): {"n": int(len(g)), **{m: v for m, v in metrics(g["label"], g["pred"]).items()}}
            for k, g in df.groupby(key, observed=True)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--sets", nargs="+", default=list(TEST_SETS),
                    help="pipeline checks may use 'val' so the test sets stay untouched during development")
    ap.add_argument("--out", default=str(RESULTS))
    args = ap.parse_args(argv)
    torch.set_num_threads(args.threads)
    tests = {n: pd.read_csv(C.PROCESSED / f"{n}.csv", dtype={"md5": str, "date": str}) for n in args.sets}
    sets = list(tests)

    for run in args.runs:
        model, ck = load_run(run)
        out = Path(args.out) / run
        out.mkdir(parents=True, exist_ok=True)
        per_set, frames = {}, []
        for name, df in tests.items():
            t0 = time.time()
            ds = PatchDataset(df, size=ck["size"], train=False)
            loader, _ = make_loader(ds, 128, args.workers, False, 0)
            loss, y, p, prob = predict(model, loader)
            assert (y == df["label"].to_numpy()).all()  # loader kept the manifest order
            per_set[name] = {"n": int(len(y)), "loss": loss, **metrics(y, p), "seconds": round(time.time() - t0, 1)}
            frames.append(df.assign(test_set=name, pred=p, prob_occupied=np.round(prob, 5)))
            print(f"{run} · {name}: acc {per_set[name]['accuracy']:.4f} F1 {per_set[name]['f1']:.4f} "
                  f"({len(y):,} patches, {per_set[name]['seconds']} s)", flush=True)
        allp = pd.concat(frames, ignore_index=True)
        result = {
            "run": run, "model": ck["model_name"], "input_size": ck["size"],
            "checkpoint_epoch": ck["epoch"], "selected_by": "best validation F1 (test sets not used)",
            "validation_at_checkpoint": {**ck["val"], "loss": ck["val_loss"]},
            "parameters": count_parameters(model),
            "checkpoint_mb": round((RUNS / run / "best.pt").stat().st_size / 2**20, 2),
            "test": {"combined": {"n": int(len(allp)), **metrics(allp["label"], allp["pred"])}, **per_set},
            "evaluated_sets": sets,
            "by_weather": {n: breakdown(allp[allp["test_set"] == n], "weather") for n in sets},
            "by_camera": {n: breakdown(allp[allp["test_set"] == n], "camera") for n in sets},
            "latency_cpu": latency(model, PatchDataset(tests[sets[-1]].head(256), size=ck["size"]), args.threads),
        }
        (out / "metrics.json").write_text(json.dumps(result, indent=2))
        allp[["test_set", "uid", "dataset", "camera", "weather", "date", "label", "pred", "prob_occupied"]].to_csv(
            out / "predictions.csv.gz", index=False)
        print(json.dumps({"run": run, "combined": result["test"]["combined"], "latency": result["latency_cpu"]}, indent=2))


if __name__ == "__main__":
    main()
