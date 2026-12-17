"""Occupancy forecasting models and the interface used by the AI service."""
from __future__ import annotations

import json
from datetime import date as Date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from .. import config as C

SERIES_ORDER = ["cnr-ext", "pklot-pucpr", "pklot-ufpr04", "pklot-ufpr05"]
WEATHERS = ["sunny", "overcast", "rainy"]
SLOT_MIN = 30


def features(d: pd.DataFrame, weather: bool = False, dow: bool = True) -> pd.DataFrame:
    x = pd.DataFrame({"series": pd.Categorical(d.series, categories=SERIES_ORDER).codes})
    if dow:
        x["dow"] = d.dow.values
    x["weekend"] = (d.dow >= 5).astype(int).values
    x["slot"] = d.slot.values
    x["slot_sin"] = np.sin(2 * np.pi * d.slot.values / 1440)
    x["slot_cos"] = np.cos(2 * np.pi * d.slot.values / 1440)
    if weather:
        x["weather"] = pd.Categorical(d.weather, categories=WEATHERS).codes
    return x


def categorical_mask(weather: bool, dow: bool = True) -> list[bool]:
    return [True] + ([True] if dow else []) + [False] * 4 + ([True] if weather else [])


class ProfileBaseline:
    """Average occupied share per key; falls back to coarser keys when a key was never seen."""

    def __init__(self, keys: list[list[str]]):
        self.keys = keys

    def fit(self, d):
        self.tables = [d.assign(weekend=d.dow >= 5).groupby(k).rate.mean() for k in self.keys]
        self.global_mean = d.groupby("series").rate.mean()
        return self

    def predict(self, d):
        d = d.assign(weekend=d.dow >= 5)
        out = pd.Series(np.nan, index=d.index)
        for k, t in zip(self.keys, self.tables):
            idx = pd.MultiIndex.from_frame(d[k]) if len(k) > 1 else d[k[0]]
            vals = pd.Series(t.reindex(idx).values, index=d.index)
            out = out.fillna(vals)
        return out.fillna(d.series.map(self.global_mean)).clip(0, 1).values


class GBM:
    """Gradient-boosted trees; `dow` chooses day of week (True) or only weekday/weekend (False)."""

    def __init__(self, params, weather=False):
        p = dict(params)
        self.dow, self.weather, self.params = bool(p.pop("dow")), weather, params
        self.model = HistGradientBoostingRegressor(categorical_features=categorical_mask(weather, self.dow),
                                                   random_state=C.SEED, **p)

    def fit(self, d):
        self.model.fit(features(d, self.weather, self.dow), d.rate)
        return self

    def predict(self, d):
        return np.clip(self.model.predict(features(d, self.weather, self.dow)), 0, 1)


def gbm(params, weather=False):
    return GBM(params, weather)


class Forecaster:
    """Loads the deployed model (models/forecaster.joblib + .json) and predicts a day profile."""

    def __init__(self, models_dir: Path):
        self.card = json.loads((Path(models_dir) / "forecaster.json").read_text(encoding="utf-8"))
        self.model = joblib.load(Path(models_dir) / "forecaster.joblib")  # our own file, written by train_forecast
        self.version = self.card["version"]

    @property
    def series(self) -> list[str]:
        return list(self.card["valid_hours"])

    def predict_day(self, series: str, day: Date) -> list[dict]:
        """Predicted occupied share for every 30-minute slot inside the car park's observed hours."""
        if series not in self.card["valid_hours"]:
            raise KeyError(series)
        h = self.card["valid_hours"][series]
        slots = list(range(h["first_slot_min"], h["last_slot_min"] + 1, SLOT_MIN))
        d = pd.DataFrame({"series": series, "dow": day.weekday(), "slot": slots, "weather": "sunny"})
        rates = self.model.predict(d)
        return [{"time": f"{s // 60:02d}:{s % 60:02d}", "slot_min": s, "rate": round(float(r), 4)}
                for s, r in zip(slots, rates)]
