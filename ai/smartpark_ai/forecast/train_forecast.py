"""Phase 7 — train and evaluate the occupancy forecaster on real dataset time series.

    python -m smartpark_ai.forecast.train_forecast

Task: predict the occupied share of a car park in a 30-minute slot from
(car park, day of week, time of day) — what the app knows about a future time.

Protocol (no look-ahead):
* chronological split per car park: first 70 % of its days = train, next 15 %
  = validation, last 15 % (at least 3 days) = test — the test is later in time;
* baselines: B0 = car park × slot average; B1 = car park × day-type
  (weekday / weekend) × slot average, falling back to B0 when unseen;
* model: gradient-boosted trees (HistGradientBoostingRegressor); its settings
  are chosen on validation only, then it is refitted on train + validation and
  evaluated once on test. A variant with the (observed) weather is evaluated
  for analysis; the app cannot know the weather, so it is not deployed.
Writes reports/phase7/ (metrics.json, test_predictions.csv, figures via
report_phase7) and models/forecaster.joblib + models/forecaster.json.
"""
from __future__ import annotations

import hashlib
import itertools
import json

import joblib
import numpy as np
import pandas as pd

from .. import config as C
from .dataset import OUT as SLOTS
from .models import SERIES_ORDER, ProfileBaseline, gbm

REPORT = C.REPORTS / "phase7"
MODELS = C.AI_ROOT / "models"
GRID = {"learning_rate": [0.03, 0.1], "max_leaf_nodes": [7, 15, 31], "max_iter": [150, 400], "l2_regularization": [0.0, 1.0],
        "loss": ["squared_error", "absolute_error"], "dow": [True, False]}


def split_days(d: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for s, g in d.groupby("series"):
        days = sorted(g.date.unique())
        n = len(days)
        n_test = max(3, round(0.15 * n))
        n_val = max(3, round(0.15 * n))
        label = {day: ("train" if i < n - n_test - n_val else "val" if i < n - n_test else "test")
                 for i, day in enumerate(days)}
        parts.append(g.assign(split=g.date.map(label)))
    return pd.concat(parts)


def errors(y, p) -> dict:
    e = np.asarray(p) - np.asarray(y)
    return {"mae_pp": round(float(np.abs(e).mean() * 100), 3), "rmse_pp": round(float(np.sqrt((e ** 2).mean()) * 100), 3),
            "bias_pp": round(float(e.mean() * 100), 3), "n_slots": int(len(e))}


def tune(train, val, weather=False):
    rows = []
    for values in itertools.product(*GRID.values()):
        params = dict(zip(GRID, values))
        rows.append({**params, **errors(val.rate, gbm(params, weather).fit(train).predict(val))})
    grid = pd.DataFrame(rows).sort_values(["mae_pp", "rmse_pp"])
    best = {k: (v.item() if hasattr(v, "item") else v) for k, v in grid.iloc[0][list(GRID)].items()}
    best["max_leaf_nodes"], best["max_iter"], best["dow"] = int(best["max_leaf_nodes"]), int(best["max_iter"]), bool(best["dow"])
    return best, grid


def valid_hours(d: pd.DataFrame) -> dict:
    """Slots observed on at least half of a car park's days: outside them no prediction is given."""
    out = {}
    for s, g in d.groupby("series"):
        share = g.groupby("slot").date.nunique() / g.date.nunique()
        ok = sorted(share[share >= 0.5].index)
        out[s] = {"first_slot_min": int(ok[0]), "last_slot_min": int(ok[-1])}
    return out


def main():
    REPORT.mkdir(parents=True, exist_ok=True)
    d = split_days(pd.read_csv(SLOTS))
    tr, va, te = (d[d.split == s] for s in ("train", "val", "test"))
    for s, g in d.groupby("series"):
        assert g[g.split == "train"].date.max() < g[g.split == "val"].date.min() < g[g.split == "test"].date.min()
    trva = pd.concat([tr, va])

    print("tuning on validation days", flush=True)
    best, grid = tune(tr, va)
    best_w, grid_w = tune(tr, va, weather=True)
    grid.to_csv(REPORT / "gbm_validation_grid.csv", index=False)

    candidates = {
        "B0 car park × slot": lambda: ProfileBaseline([["series", "slot"]]),
        "B1 car park × day type × slot": lambda: ProfileBaseline([["series", "weekend", "slot"], ["series", "slot"]]),
        "B2 car park × weekday × slot": lambda: ProfileBaseline([["series", "dow", "slot"], ["series", "weekend", "slot"],
                                                                 ["series", "slot"]]),
        "GBM": lambda: gbm(best),
        "GBM + weather": lambda: gbm(best_w, True),
    }
    val_scores = {k: errors(va.rate, make().fit(tr).predict(va)) for k, make in candidates.items()}
    # the deployed model is chosen on validation only; weather is unknown at prediction time
    deployable = [k for k in candidates if k != "GBM + weather"]
    chosen = min(deployable, key=lambda k: val_scores[k]["mae_pp"])
    print(f"chosen on validation: {chosen}", flush=True)

    # final fit on train + validation, single evaluation on test
    fitted = {k: make().fit(trva) for k, make in candidates.items()}
    preds = {k: m.predict(te) for k, m in fitted.items()}
    test = {k: {"overall": errors(te.rate, p),
                "by_series": {s: errors(te.rate[te.series == s], p[(te.series == s).values]) for s in SERIES_ORDER}}
            for k, p in preds.items()}
    out = te[["series", "date", "dow", "slot", "rate", "weather"]].copy()
    for k, p in preds.items():
        out[k] = p
    out.to_csv(REPORT / "test_predictions.csv", index=False)
    final = fitted[chosen]

    hours = valid_hours(d)
    metrics = {
        "split": {s: {sp: sorted(g[g.split == sp].date.unique().tolist()) for sp in ("train", "val", "test")}
                  for s, g in d.groupby("series")},
        "slots": {sp: int((d.split == sp).sum()) for sp in ("train", "val", "test")},
        "gbm_params": best, "gbm_weather_params": best_w, "chosen_on_validation": chosen,
        "validation": val_scores, "test": test, "valid_hours": hours,
    }
    (REPORT / "metrics.json").write_text(json.dumps(metrics, indent=2))

    path = MODELS / "forecaster.joblib"
    joblib.dump(final, path)
    card = {
        "name": f"Occupancy forecaster — {chosen}", "kind": chosen, "version": "phase7-v1",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "slot_minutes": 30,
        "features": ["car park", "day of week", "weekend", "time of day"], "series": SERIES_ORDER,
        "chosen_on_validation": {k: v["mae_pp"] for k, v in val_scores.items()},
        "params": best if chosen == "GBM" else None, "trained_on": "train + validation days of the real dataset series (no app data)",
        "valid_hours": hours, "data_period": {s: [g.date.min(), g.date.max()] for s, g in d.groupby("series")},
        "test": {k: v["overall"] for k, v in test.items()},
    }
    (MODELS / "forecaster.json").write_text(json.dumps(card, indent=2))
    for k, v in test.items():
        print(f"{k:32s} test MAE {v['overall']['mae_pp']:.2f} pp  RMSE {v['overall']['rmse_pp']:.2f} pp")


if __name__ == "__main__":
    main()
