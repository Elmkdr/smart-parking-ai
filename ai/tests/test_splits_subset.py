"""Split / subset logic on synthetic manifests (no dataset needed)."""
import numpy as np
import pandas as pd
import pytest

from smartpark_ai.data import splits as S
from smartpark_ai.data.subset import _allocate, balanced_sample, natural_sample


def synthetic(n_days=20, per_group=30, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for ds, cams in (("cnr_ext", ["camera1", "camera2"]), ("pklot", ["PUCPR", "UFPR04", "UFPR05"])):
        for cam in cams:
            for d in range(n_days):
                # like the real data, each PKLot lot was recorded in its own period
                month = {"PUCPR": "09", "UFPR04": "10", "UFPR05": "11"}.get(cam)
                date = f"2015-11-{d + 1:02d}" if ds == "cnr_ext" else f"2012-{month}-{d + 1:02d}"
                weather = ["sunny", "overcast", "rainy"][d % 3]
                for k in range(per_group):
                    rows.append({"uid": f"{ds}:{cam}:{date}:{k}", "dataset": ds, "lot": "CNR" if ds == "cnr_ext" else cam,
                                 "camera": cam, "weather": weather, "date": date, "time": "10:00", "slot": k,
                                 "label": int(rng.random() < 0.6), "ok": 1, "md5": f"{ds}{cam}{date}{k}",
                                 "pack": "x.pack", "offset": 0, "nbytes": 1})
    return pd.DataFrame(rows)


@pytest.fixture
def official(monkeypatch):
    days = {f"2015-11-{d:02d}": ("train" if d <= 12 else "val" if d <= 15 else "test") for d in range(1, 21)}
    monkeypatch.setattr(S, "cnr_official_days", lambda *a, **k: days)
    monkeypatch.setattr(S, "cnr_label_conflicts", lambda *a, **k: set())
    return days


def test_group_split_is_leak_free_and_covers_every_lot(official):
    df = synthetic()
    split, info = S.assign_splits(df)
    assert set(split.unique()) <= {"train", "val", "test"}
    assert S.check_leakage(df, split) == {"groups_in_several_splits": 0, "days_in_several_splits": 0,
                                          "identical_images_across_splits": 0, "groups": 100}
    pk = df.assign(split=split)[df["dataset"] == "pklot"]
    for lot, g in pk.groupby("lot"):
        assert set(g["split"]) == {"train", "val", "test"}, lot
        assert set(g[g["split"] == "test"]["weather"]) == {"sunny", "overcast", "rainy"}
    cnr = df.assign(split=split)[df["dataset"] == "cnr_ext"]
    assert (cnr["date"].map(official) == cnr["split"]).all()


def test_split_is_deterministic(official):
    df = synthetic()
    a, _ = S.assign_splits(df, seed=7)
    b, _ = S.assign_splits(df, seed=7)
    assert (a == b).all()


def test_exact_duplicates_are_removed_from_the_later_split(official):
    df = synthetic()
    split0, _ = S.assign_splits(df)
    tr, te = df.index[split0 == "train"][0], df.index[split0 == "test"][0]
    df.loc[te, "md5"] = df.loc[tr, "md5"]  # same image bytes in train and test
    split, info = S.assign_splits(df)
    assert split[tr] == "train" and split[te] == "excluded_duplicate"
    assert info["duplicates_removed_from_later_split"]["test"] == 1
    assert S.check_leakage(df, split)["identical_images_across_splits"] == 0


def test_corrupt_and_unlabelled_are_excluded(official):
    df = synthetic()
    df.loc[0, "ok"] = 0
    df.loc[1, "label"] = -1
    split, info = S.assign_splits(df)
    assert split[0] == split[1] == "excluded" and info["excluded_unusable"] == 2


def test_check_leakage_detects_a_shared_group():
    df = synthetic(n_days=2, per_group=4)
    split = pd.Series("train", index=df.index)
    split.iloc[0] = "test"  # one patch of a train group moved to test
    assert S.check_leakage(df, split)["groups_in_several_splits"] == 1


def test_allocate_is_proportional_capped_and_exact():
    sizes = pd.Series({"a": 1000, "b": 100, "c": 5})
    alloc = _allocate(sizes, 300)
    assert alloc.sum() == 300 and (alloc <= sizes).all() and alloc["a"] > alloc["b"] > 0
    assert _allocate(sizes, 5000).equals(sizes.astype("int64"))  # more than available: everything


def test_balanced_sample_balances_labels_and_datasets():
    df = synthetic(per_group=40)
    sub = balanced_sample(df, 1000, {"cnr_ext": 0.5, "pklot": 0.5})
    assert len(sub) == 1000 and sub["uid"].is_unique
    counts = sub.groupby(["dataset", "label"]).size()
    assert (counts == 250).all()
    assert set(sub[sub["dataset"] == "pklot"]["camera"]) == {"PUCPR", "UFPR04", "UFPR05"}


def test_balanced_sample_refuses_impossible_quota():
    with pytest.raises(ValueError):
        balanced_sample(synthetic(n_days=1, per_group=2), 1000, {"cnr_ext": 0.5, "pklot": 0.5})


def test_natural_sample_keeps_class_ratio():
    df = synthetic(per_group=50)
    sub = natural_sample(df, 1500)
    assert len(sub) == 1500 and sub["uid"].is_unique
    assert abs(sub["label"].mean() - df["label"].mean()) < 0.02


def test_label_conflicts_are_excluded(official, monkeypatch):
    df = synthetic()
    monkeypatch.setattr(S, "cnr_label_conflicts", lambda *a, **k: {df.loc[3, "uid"]})
    split, info = S.assign_splits(df)
    assert split[3] == "excluded_label_conflict" and info["excluded_label_conflict"] == 1


def test_identical_images_with_contradictory_labels_are_all_excluded(official):
    df = synthetic()
    same_split = df.index[(df["dataset"] == "pklot")][:2]
    df.loc[same_split, "md5"] = "dup"
    df.loc[same_split, "label"] = [0, 1]
    split, info = S.assign_splits(df)
    assert (split[same_split] == "excluded_duplicate_label_conflict").all()
    assert info["excluded_duplicate_label_conflict"] == 2
