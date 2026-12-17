"""Phase 5 results: the reported metrics must be reproducible from the saved
per-patch predictions, and every test patch must be predicted exactly once.
Skipped when the evaluation has not been run."""
import json

import pandas as pd
import pytest
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

from smartpark_ai import config as C

RESULTS = C.REPORTS / "phase5" / "results"
RUNS = sorted(p.name for p in RESULTS.glob("main_*") if (p / "metrics.json").exists()) if RESULTS.exists() else []
pytestmark = pytest.mark.skipif(not RUNS, reason="Phase 5 evaluation not run")


@pytest.mark.parametrize("run", RUNS)
def test_metrics_match_predictions(run):
    m = json.loads((RESULTS / run / "metrics.json").read_text())
    p = pd.read_csv(RESULTS / run / "predictions.csv.gz")
    assert p["uid"].is_unique
    for name in ["combined", *m["evaluated_sets"]]:
        g = p if name == "combined" else p[p["test_set"] == name]
        ref = m["test"][name]
        assert len(g) == ref["n"]
        assert confusion_matrix(g["label"], g["pred"], labels=[0, 1]).tolist() == ref["confusion_matrix"]
        for fn, key in ((accuracy_score, "accuracy"), (precision_score, "precision"),
                        (recall_score, "recall"), (f1_score, "f1")):
            assert fn(g["label"], g["pred"]) == pytest.approx(ref[key], abs=1e-12)


@pytest.mark.parametrize("run", RUNS)
def test_every_test_patch_predicted_with_true_label(run):
    m = json.loads((RESULTS / run / "metrics.json").read_text())
    missing = [s for s in m["evaluated_sets"] if not (C.PROCESSED / f"{s}.csv").exists()]
    if missing:  # ai/data/ is git-ignored: built by smartpark_ai.data.prepare
        pytest.skip(f"prepared data not built: {', '.join(missing)}")
    p = pd.read_csv(RESULTS / run / "predictions.csv.gz")
    for s in m["evaluated_sets"]:
        t = pd.read_csv(C.PROCESSED / f"{s}.csv")
        g = p[p["test_set"] == s].merge(t[["uid", "label"]], on="uid", suffixes=("", "_csv"))
        assert len(g) == len(t) == (p["test_set"] == s).sum()
        assert (g["label"] == g["label_csv"]).all()
