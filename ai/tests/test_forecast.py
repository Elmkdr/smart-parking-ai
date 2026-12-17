"""Phase 7 — occupancy forecasting: data, split, baselines and the deployed model."""
from datetime import date

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from smartpark_ai import config as C
from smartpark_ai.forecast.dataset import OUT as SLOTS
from smartpark_ai.forecast.models import SERIES_ORDER, Forecaster, ProfileBaseline
from smartpark_ai.forecast.train_forecast import errors, split_days

MODELS = C.AI_ROOT / "models"
REPORT = C.AI_ROOT / "reports" / "phase7"
needs_slots = pytest.mark.skipif(not SLOTS.exists(), reason="run smartpark_ai.forecast.dataset first")
needs_model = pytest.mark.skipif(not (MODELS / "forecaster.json").exists(), reason="run train_forecast first")


def _toy():
    rows = []
    for s in ["a", "b"]:
        for i in range(20):
            day = pd.Timestamp("2020-01-01") + pd.Timedelta(days=i)
            for slot in (480, 510):
                rows.append({"series": s, "date": day.strftime("%Y-%m-%d"), "dow": day.day_of_week,
                             "slot": slot, "rate": 0.5})
    return pd.DataFrame(rows)


def test_split_is_chronological_per_series():
    d = split_days(_toy())
    for _, g in d.groupby("series"):
        last = {k: v.date.max() for k, v in g.groupby("split")}
        first = {k: v.date.min() for k, v in g.groupby("split")}
        assert last["train"] < first["val"] and last["val"] < first["test"]
        assert g[g.split == "test"].date.nunique() >= 3 and g[g.split == "val"].date.nunique() >= 3


def test_baseline_falls_back_to_coarser_keys():
    train = pd.DataFrame({"series": ["a"] * 4, "dow": [0, 0, 1, 1], "slot": [480, 510, 480, 510],
                          "rate": [0.2, 0.4, 0.6, 0.8]})
    m = ProfileBaseline([["series", "dow", "slot"], ["series", "slot"]]).fit(train)
    test = pd.DataFrame({"series": ["a", "a", "a"], "dow": [0, 6, 6], "slot": [480, 480, 999]})
    p = m.predict(test)
    assert p[0] == pytest.approx(0.2)  # exact key
    assert p[1] == pytest.approx(0.4)  # unseen day -> car park x slot mean (0.2, 0.6)
    assert p[2] == pytest.approx(0.5)  # unseen slot -> car park mean


def test_errors_in_percentage_points():
    e = errors([0.5, 0.5], [0.6, 0.3])
    assert e["mae_pp"] == pytest.approx(15.0) and e["bias_pp"] == pytest.approx(-5.0) and e["n_slots"] == 2


@needs_slots
def test_slots_from_real_data():
    d = pd.read_csv(SLOTS)
    assert set(d.series) == set(SERIES_ORDER)
    assert d.rate.between(0, 1).all() and (d.n_obs > 0).all()
    assert not d.duplicated(["series", "date", "slot"]).any()
    assert (d.slot % 30 == 0).all()
    pd.to_datetime(d.date, format="%Y-%m-%d")  # every date valid (the month-14 folder was corrected)
    u5 = d[d.series == "pklot-ufpr05"]
    assert "2013-04-16" in set(u5.date) and not d.date.str.contains("-14-").any()
    dow = pd.to_datetime(d.date).dt.day_of_week
    assert (dow == d.dow).all()


@needs_model
def test_deployed_model_matches_card_and_metrics():
    card = json.loads((MODELS / "forecaster.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((MODELS / "forecaster.joblib").read_bytes()).hexdigest() == card["sha256"]
    m = json.loads((REPORT / "metrics.json").read_text(encoding="utf-8"))
    chosen = m["chosen_on_validation"]
    usable = {k: v for k, v in m["validation"].items() if "weather" not in k}
    assert chosen == min(usable, key=lambda k: usable[k]["mae_pp"])  # selected on validation only
    assert card["kind"] == chosen and min(card["chosen_on_validation"], key=card["chosen_on_validation"].get) == chosen


@needs_model
def test_forecaster_predicts_within_observed_hours():
    fc = Forecaster(MODELS)
    assert sorted(fc.series) == sorted(SERIES_ORDER)
    for s in fc.series:
        h = fc.card["valid_hours"][s]
        day = fc.predict_day(s, date(2026, 12, 14))
        assert day[0]["slot_min"] == h["first_slot_min"] and day[-1]["slot_min"] == h["last_slot_min"]
        assert np.diff([p["slot_min"] for p in day]).tolist() == [30] * (len(day) - 1)
        assert all(0 <= p["rate"] <= 1 for p in day)
    with pytest.raises(KeyError):
        fc.predict_day("unknown", date(2026, 12, 14))


@needs_model
def test_forecaster_separates_weekday_and_weekend():
    fc = Forecaster(MODELS)
    mon = {p["time"]: p["rate"] for p in fc.predict_day("pklot-ufpr05", date(2026, 12, 14))}
    sat = {p["time"]: p["rate"] for p in fc.predict_day("pklot-ufpr05", date(2026, 12, 19))}
    assert mon["10:00"] > 0.8 and sat["10:00"] < 0.3
