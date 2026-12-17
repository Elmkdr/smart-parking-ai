"""Subsets small enough for CPU training.

* `balanced_sample` (train / val): fixed share per dataset, 50 % free / 50 %
  occupied, and inside each (dataset, label) the quota is spread over the
  (camera, weather) strata in proportion to their size. A stratum smaller than
  its quota gives all it has and the remainder is redistributed.
* `natural_sample` (test): keeps the real class distribution, proportional
  per (dataset, camera, weather) — test sets must not be rebalanced.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config as C


def _allocate(sizes: pd.Series, quota: int) -> pd.Series:
    """Integer allocation ≤ sizes, summing to min(quota, sizes.sum()), proportional to sizes."""
    alloc = pd.Series(0, index=sizes.index, dtype="int64")
    remaining, open_ = min(quota, int(sizes.sum())), sizes.index
    while remaining > 0 and len(open_):
        cap = sizes[open_] - alloc[open_]
        share = cap / cap.sum() * remaining
        add = np.minimum(np.floor(share).astype("int64"), cap)
        if add.sum() == 0:  # rounding left a few: give one each to the biggest strata
            order = cap.sort_values(ascending=False).index[:remaining]
            add = pd.Series(0, index=open_, dtype="int64")
            add[order] = 1
            add = np.minimum(add, cap)
        alloc[open_] += add
        remaining -= int(add.sum())
        open_ = [i for i in open_ if alloc[i] < sizes[i]]
    return alloc


def balanced_sample(df: pd.DataFrame, n: int, shares: dict[str, float], seed: int = C.SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    parts = []
    for dataset, share in shares.items():
        for label in (0, 1):
            pool = df[(df["dataset"] == dataset) & (df["label"] == label)]
            quota = int(round(n * share / 2))
            if len(pool) < quota:
                raise ValueError(f"{dataset}/{label}: {len(pool)} patches available, {quota} requested")
            strata = pool.groupby(["camera", "weather"], observed=True)
            alloc = _allocate(strata.size(), quota)
            for key, g in strata:
                k = int(alloc.get(key, 0))
                if k:
                    parts.append(g.iloc[rng.choice(len(g), size=k, replace=False)])
    out = pd.concat(parts)
    return out.iloc[rng.permutation(len(out))]


def natural_sample(df: pd.DataFrame, n: int | None, seed: int = C.SEED) -> pd.DataFrame:
    if n is None or n >= len(df):
        return df.sample(frac=1, random_state=seed)
    rng = np.random.default_rng(seed)
    strata = df.groupby(["dataset", "camera", "weather", "label"], observed=True)
    alloc = _allocate(strata.size(), n)
    parts = [g.iloc[rng.choice(len(g), size=int(alloc[k]), replace=False)] for k, g in strata if alloc.get(k, 0)]
    out = pd.concat(parts)
    return out.iloc[rng.permutation(len(out))]
