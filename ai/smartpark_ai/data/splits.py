"""Leak-free train / val / test splits.

Why not a random split per image: a camera photographs the same slots every
few minutes, so two patches of one slot on one day are near-identical. A random
split puts such twins on both sides and inflates test scores. Here the unit of
splitting is a whole group (dataset, camera/lot, day): all patches of a day go
to exactly one split.

* CNR-EXT: the authors' official day lists (splits.zip) — comparable with the
  published results (Amato et al., 2017).
* PKLot: per lot, days are shuffled (fixed seed) inside each weather bucket and
  cut 60/15/25 %, so every lot and weather appears in each split when possible.

Then exact duplicates (same MD5) are removed from a later split if present in
an earlier one (train > val > test), and the result is verified by
`check_leakage`.
"""
from __future__ import annotations

import zipfile

import numpy as np
import pandas as pd

from .. import config as C

SPLITS = ("train", "val", "test")
_ORDER = {s: i for i, s in enumerate(SPLITS)}


def load_manifest(path=C.MANIFEST) -> pd.DataFrame:
    cat = ["dataset", "lot", "camera", "weather", "date", "pack"]
    df = pd.read_csv(path, dtype={c: "category" for c in cat} | {"md5": "string", "uid": "string", "time": "string"})
    return df


def cnr_official_days(splits_zip=C.CNR_SPLITS_ZIP) -> dict[str, str]:
    out: dict[str, str] = {}
    with zipfile.ZipFile(splits_zip) as z:
        for split in SPLITS:
            for day in z.read(f"splits/CNRPark-EXT/{split}_days.txt").decode().split():
                if day in out and out[day] != split:
                    raise ValueError(f"official day {day} listed in two splits")
                out[day] = split
    return out


def cnr_label_conflicts(csv_path=C.CNR_CSV, patches_zip=C.CNR_PATCHES_ZIP) -> set[str]:
    """uids whose label differs between LABELS/all.txt (zip) and the dataset CSV.

    Neither source can be trusted for these patches, so they are excluded.
    """
    import csv

    with zipfile.ZipFile(patches_zip) as z:
        lab = dict(l.rsplit(" ", 1) for l in z.read("LABELS/all.txt").decode().splitlines() if l.strip())
    out = set()
    with open(csv_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            u = r["image_url"]
            if u.startswith("CNR-EXT/PATCHES/"):
                rel = u[len("CNR-EXT/PATCHES/"):]
                if rel in lab and int(lab[rel]) != int(r["occupancy"]):
                    out.add(f"cnr_ext:{rel}")
    return out


def day_split(groups: pd.DataFrame, ratios=(0.60, 0.15, 0.25), seed: int = C.SEED) -> dict[tuple, str]:
    """`groups`: one row per (lot, date) with its dominant weather → {(lot, date): split}."""
    rng = np.random.default_rng(seed)
    out = {}
    for (lot, weather), g in groups.sort_values(["lot", "weather", "date"]).groupby(["lot", "weather"], observed=True):
        days = list(g["date"])
        rng.shuffle(days)
        n = len(days)
        n_test = max(1, round(n * ratios[2])) if n >= 2 else 0
        n_val = max(1, round(n * ratios[1])) if n >= 3 else 0
        for i, d in enumerate(days):
            out[(lot, d)] = "test" if i < n_test else "val" if i < n_test + n_val else "train"
    return out


def assign_splits(df: pd.DataFrame, seed: int = C.SEED) -> tuple[pd.Series, dict]:
    """Split name per row ('excluded' for corrupt / unlabelled patches) + info dict."""
    split = pd.Series("excluded", index=df.index, dtype="object")
    usable = (df["ok"] == 1) & (df["label"].isin([0, 1]))
    conflicts = cnr_label_conflicts() if (df["dataset"] == "cnr_ext").any() else set()
    conflicted = df["uid"].isin(conflicts)
    split[conflicted] = "excluded_label_conflict"
    usable &= ~conflicted
    # identical bytes with contradictory labels (PKLot: same slot+time saved as Empty AND
    # Occupied; CNR-EXT: a pure black frame reused for many slots) -> no trustworthy label
    n_labels = df.loc[usable].groupby("md5")["label"].transform("nunique")
    ambiguous = pd.Series(False, index=df.index)
    ambiguous[n_labels.index] = n_labels > 1
    split[ambiguous] = "excluded_duplicate_label_conflict"
    usable &= ~ambiguous

    cnr = usable & (df["dataset"] == "cnr_ext")
    days = cnr_official_days()
    split[cnr] = df.loc[cnr, "date"].astype(str).map(days).fillna("unassigned")

    pk = usable & (df["dataset"] == "pklot")
    sub = df.loc[pk, ["lot", "date", "weather"]].astype(str)
    dominant = sub.groupby(["lot", "date"])["weather"].agg(lambda w: w.value_counts().index[0]).reset_index()
    mapping = day_split(dominant, seed=seed)
    split[pk] = [mapping[(l, d)] for l, d in zip(sub["lot"], sub["date"])]

    # exact duplicates: keep the copy in the earliest split only
    dropped = {"val": 0, "test": 0}
    rank = split.map(_ORDER)
    in_split = rank.notna()
    first_rank = rank[in_split].groupby(df.loc[in_split, "md5"]).transform("min")
    dup_later = in_split & (rank > first_rank.reindex(df.index))
    for s in ("val", "test"):
        dropped[s] = int((dup_later & (split == s)).sum())
    split[dup_later] = "excluded_duplicate"

    info = {
        "cnr_official_days": days,
        "pklot_day_split": {f"{l}/{d}": s for (l, d), s in sorted(mapping.items())},
        "excluded_unusable": int(((df["ok"] != 1) | ~df["label"].isin([0, 1])).sum()),
        "excluded_label_conflict": int(conflicted.sum()),
        "excluded_duplicate_label_conflict": int(ambiguous.sum()),
        "unassigned_cnr_days": sorted(df.loc[cnr & (split == "unassigned"), "date"].astype(str).unique()),
        "duplicates_removed_from_later_split": dropped,
    }
    return split, info


def check_leakage(df: pd.DataFrame, split: pd.Series) -> dict:
    """Facts that must hold for the split to be leak-free (all counts should be 0)."""
    m = split.isin(SPLITS)
    d = df.loc[m, ["dataset", "camera", "date", "md5"]].astype(str).assign(split=split[m].values)
    groups = d.groupby(["dataset", "camera", "date"])["split"].nunique()
    md5 = d.groupby("md5")["split"].nunique()
    days = d.groupby(["dataset", "date"])["split"].nunique()
    return {
        "groups_in_several_splits": int((groups > 1).sum()),
        "days_in_several_splits": int((days > 1).sum()),
        "identical_images_across_splits": int((md5 > 1).sum()),
        "groups": int(len(groups)),
    }
