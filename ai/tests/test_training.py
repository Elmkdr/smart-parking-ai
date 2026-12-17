from pathlib import Path

import pandas as pd
import pytest
import torch

from smartpark_ai import config as C
from smartpark_ai.models import build_model, count_parameters
from smartpark_ai.train import EpochSampler, leak_guard, metrics


@pytest.mark.parametrize("size", [96, 128, 224])
def test_malexnet_shapes(size):
    m = build_model("malexnet", size)
    assert m(torch.zeros(3, 3, size, size)).shape == (3, 2)
    assert count_parameters(m) < 200_000  # "mini" AlexNet


def test_mobilenet_head_has_two_classes():
    m = build_model("mobilenet_v3_small", 128, pretrained=False)
    m.eval()
    assert m(torch.zeros(2, 3, 128, 128)).shape == (2, 2)


def test_metrics_on_a_known_example():
    # y: 3 occupied, 2 free; predictions: 2 TP, 1 FN, 1 FP, 1 TN
    m = metrics([1, 1, 1, 0, 0], [1, 1, 0, 1, 0])
    assert m["confusion_matrix"] == [[1, 1], [1, 2]]
    assert m["accuracy"] == pytest.approx(3 / 5)
    assert m["precision"] == pytest.approx(2 / 3) and m["recall"] == pytest.approx(2 / 3)
    assert m["f1"] == pytest.approx(2 / 3)


def test_epoch_sampler_is_reproducible_and_changes_per_epoch():
    s = EpochSampler(10, seed=1, shuffle=True)
    a = list(s)
    assert sorted(i for _, i in a) == list(range(10)) and all(e == 0 for e, _ in a)
    assert list(s) == a
    s.set_epoch(1)
    assert [i for _, i in s] != [i for _, i in a]


def test_leak_guard_refuses_test_manifests():
    df = pd.DataFrame(columns=["uid", "md5", "dataset", "camera", "date"])
    with pytest.raises(SystemExit):
        leak_guard(Path("test_pklot.csv"), Path("val.csv"), df, df)


@pytest.mark.skipif(not (C.PROCESSED / "test_pklot.csv").exists(), reason="prepared data not built")
def test_leak_guard_detects_a_shared_group():
    t = pd.read_csv(C.PROCESSED / "test_pklot.csv", dtype=str).head(1)
    clean = pd.read_csv(C.PROCESSED / "val.csv", dtype={"md5": str, "date": str}).head(5)
    # a train row from the same camera and day as a test image (different file)
    leaky = t.assign(uid="pklot:other.jpg", md5="0" * 32)
    with pytest.raises(SystemExit):
        leak_guard(Path("train.csv"), Path("val.csv"), leaky, clean)
    assert leak_guard(Path("train.csv"), Path("val.csv"), clean, clean)["val_vs_test_pklot"] == {"uid": 0, "md5": 0, "group": 0}
