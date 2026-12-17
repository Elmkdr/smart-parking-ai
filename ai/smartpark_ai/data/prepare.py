"""Splits + training subsets from the full manifest.

    python -m smartpark_ai.data.prepare [--train 40000] [--val 8000] [--test-pklot 40000]

Writes data/processed/{train,val,test_cnr_ext,test_pklot}.csv, the split of
every patch (splits_all.csv.gz) and reports/phase4/splits.json. Refuses to
write anything if a leakage check fails.
"""
from __future__ import annotations

import argparse
import json

import pandas as pd

from .. import config as C
from .splits import SPLITS, assign_splits, check_leakage, load_manifest
from .subset import balanced_sample, natural_sample

OUT_COLUMNS = ["uid", "dataset", "lot", "camera", "weather", "date", "time", "slot", "label",
               "pack", "offset", "nbytes", "md5"]
SHARES = {"cnr_ext": 0.5, "pklot": 0.5}


def composition(df: pd.DataFrame) -> dict:
    g = df.groupby(["dataset", "label"], observed=True).size()
    return {"rows": int(len(df)), **{f"{d}/{C.LABELS[l]}": int(n) for (d, l), n in g.items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--train", type=int, default=40_000)
    ap.add_argument("--val", type=int, default=8_000)
    ap.add_argument("--test-pklot", type=int, default=40_000, help="natural-distribution sample of the PKLot test days")
    ap.add_argument("--seed", type=int, default=C.SEED)
    args = ap.parse_args(argv)

    df = load_manifest()
    split, info = assign_splits(df, seed=args.seed)
    leaks = check_leakage(df, split)
    print("leakage checks:", leaks)
    if leaks["groups_in_several_splits"] or leaks["days_in_several_splits"] or leaks["identical_images_across_splits"]:
        raise SystemExit("leakage detected: nothing written")
    if info["unassigned_cnr_days"]:
        raise SystemExit(f"CNR days missing from the official lists: {info['unassigned_cnr_days']}")

    df["split"] = split
    full = {s: df[df["split"] == s] for s in SPLITS}
    outputs = {
        "train": balanced_sample(full["train"], args.train, SHARES, seed=args.seed),
        "val": balanced_sample(full["val"], args.val, SHARES, seed=args.seed + 1),
        "test_cnr_ext": natural_sample(full["test"][full["test"]["dataset"] == "cnr_ext"], None, seed=args.seed + 2),
        "test_pklot": natural_sample(full["test"][full["test"]["dataset"] == "pklot"], args.test_pklot, seed=args.seed + 3),
    }
    # every subset row must come from its own split (defence in depth)
    for name, sub in outputs.items():
        expected = "test" if name.startswith("test") else name
        assert (sub["split"] == expected).all(), name
    assert not set(outputs["train"]["uid"]) & (set(outputs["val"]["uid"]) | set(outputs["test_cnr_ext"]["uid"]) | set(outputs["test_pklot"]["uid"]))

    C.PROCESSED.mkdir(parents=True, exist_ok=True)
    for name, sub in outputs.items():
        sub[OUT_COLUMNS].to_csv(C.PROCESSED / f"{name}.csv", index=False)
    df[["uid", "split"]].to_csv(C.PROCESSED / "splits_all.csv.gz", index=False)

    report = {
        "seed": args.seed,
        "method": "group split by (dataset, camera, day); CNR-EXT official days, PKLot 60/15/25 % of days per lot and weather",
        "leakage_checks": leaks,
        "full_splits": {s: composition(full[s]) for s in SPLITS},
        "excluded": {k: int(v) for k, v in df["split"][~df["split"].isin(SPLITS)].value_counts().items()},
        "subsets": {k: composition(v) for k, v in outputs.items()},
        **info,
    }
    out = C.REPORTS / "phase4"
    out.mkdir(parents=True, exist_ok=True)
    (out / "splits.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("full_splits", "excluded", "subsets", "duplicates_removed_from_later_split")}, indent=2))


if __name__ == "__main__":
    main()
