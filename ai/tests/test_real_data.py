"""Checks on the real prepared data (skipped when it has not been built)."""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from smartpark_ai import config as C
from smartpark_ai.data.dataset import PatchDataset

FILES = {n: C.PROCESSED / f"{n}.csv" for n in ("train", "val", "test_cnr_ext", "test_pklot")}
pytestmark = pytest.mark.skipif(not all(p.exists() for p in FILES.values()), reason="prepared data not built")


@pytest.fixture(scope="module")
def sets():
    return {n: pd.read_csv(p, dtype={"md5": str, "date": str}) for n, p in FILES.items()}


def test_no_image_and_no_group_shared_between_sets(sets):
    groups = {n: set(zip(d["dataset"], d["camera"], d["date"])) for n, d in sets.items()}
    uids = {n: set(d["uid"]) for n, d in sets.items()}
    md5s = {n: set(d["md5"]) for n, d in sets.items()}
    names = list(sets)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            assert not uids[a] & uids[b], (a, b)
            assert not md5s[a] & md5s[b], (a, b)
            assert not groups[a] & groups[b], (a, b)


def test_train_and_val_are_balanced(sets):
    for n in ("train", "val"):
        c = sets[n].groupby(["dataset", "label"]).size()
        assert c.max() - c.min() <= 1, (n, c.to_dict())


def test_test_sets_keep_natural_distribution(sets):
    # rebalancing a test set would misrepresent real-world accuracy
    full = json.loads((C.REPORTS / "phase4" / "splits.json").read_text())["full_splits"]["test"]
    assert sets["test_cnr_ext"]["dataset"].eq("cnr_ext").all()
    assert len(sets["test_cnr_ext"]) == full["cnr_ext/free"] + full["cnr_ext/occupied"]  # all CNR test days
    pk_share = full["pklot/occupied"] / (full["pklot/free"] + full["pklot/occupied"])
    assert sets["test_pklot"]["dataset"].eq("pklot").all()
    assert abs(sets["test_pklot"]["label"].mean() - pk_share) < 0.005


@pytest.mark.parametrize("name", list(FILES))
def test_random_samples_read_back_intact(sets, name):
    d = sets[name].sample(200, random_state=0)
    ds = PatchDataset(d, size=64)
    for i in range(len(d)):
        assert hashlib.md5(ds.raw(i)).hexdigest() == d["md5"].iloc[i]
    x, y = ds[0]
    assert x.shape == (3, 64, 64) and np.isfinite(x).all() and y in (0, 1)


def test_no_duplicate_image_inside_a_set(sets):
    # identical images with contradictory labels were excluded at the split step
    for n, d in sets.items():
        assert d["md5"].is_unique, n


def test_excluded_rows_are_accounted_for():
    r = json.loads((C.REPORTS / "phase4" / "splits.json").read_text())
    in_splits = sum(v["rows"] for v in r["full_splits"].values())
    assert in_splits + sum(r["excluded"].values()) == 144_965 + 695_851  # every indexed patch
    assert r["excluded"] == {"excluded_duplicate_label_conflict": 194, "excluded_label_conflict": 26}
