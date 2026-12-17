"""Real occupancy time series from the dataset timestamps (Phase 7).

    python -m smartpark_ai.forecast.dataset

One row per (car park, day, 30-minute slot): the measured share of occupied
spaces in that slot. Sources — official labels only, never the app's demo data:
* PKLot (UFPR04, UFPR05, PUCPR): every full image's XML counts,
  rate = occupied / (occupied + free); spaces without a label are left out.
* CNR-EXT: the 9 cameras watch ONE car park (114 of its 164 spaces are seen by
  several cameras), so it is one series: per slot and space, the mean label of
  all its observations, then the mean over the spaces observed. Patches excluded
  in Phase 4 (contradictory labels) are left out.

Data correction (documented, verified): one PKLot folder is dated "2013-14-16"
(month 14). Its 53 images have exactly the timestamps and per-image occupied
counts of the patches dated 2013-04-16, the day after the lot's previous
date, so the date is corrected to 2013-04-16.
"""
from __future__ import annotations

import json

import pandas as pd

from .. import config as C

SLOT_MIN = 30
OUT = C.PROCESSED / "occupancy_slots.csv"
DATE_FIXES = {("UFPR05", "2013-14-16"): "2013-04-16"}
SERIES = {"PUCPR": "pklot-pucpr", "UFPR04": "pklot-ufpr04", "UFPR05": "pklot-ufpr05"}
CNR_SERIES = "cnr-ext"


def _slot(minutes: pd.Series) -> pd.Series:
    return (minutes // SLOT_MIN) * SLOT_MIN


def pklot_slots() -> pd.DataFrame:
    f = pd.read_csv(C.FULL_MANIFEST)
    for (lot, bad), good in DATE_FIXES.items():
        f.loc[(f.lot == lot) & (f.date == bad), "date"] = good
    f = f[(f.n_occupied + f.n_free) > 0].copy()
    t = pd.to_datetime(f.time, format="%H:%M:%S")
    f["slot"] = _slot(t.dt.hour * 60 + t.dt.minute)
    f["rate"] = f.n_occupied / (f.n_occupied + f.n_free)
    f["series"] = f.lot.map(SERIES)
    g = f.groupby(["series", "date", "slot"]).agg(rate=("rate", "mean"), n_obs=("rate", "size"),
                                                  weather=("weather", lambda w: w.mode().iloc[0]),
                                                  spaces=("n_spaces", "max")).reset_index()
    return g


def cnr_slots() -> pd.DataFrame:
    m = pd.read_csv(C.MANIFEST, usecols=["uid", "dataset", "date", "time", "slot", "label", "weather"])
    m = m[m.dataset == "cnr_ext"]
    split = pd.read_csv(C.PROCESSED / "splits_all.csv.gz")
    m = m.merge(split, on="uid")
    m = m[m.split.isin(["train", "val", "test"])]  # drop the Phase 4 exclusions
    t = pd.to_datetime(m.time, format="%H:%M")
    m["tslot"] = _slot(t.dt.hour * 60 + t.dt.minute)
    per_space = m.groupby(["date", "tslot", "slot"]).agg(label=("label", "mean"), weather=("weather", "first"),
                                                         n=("label", "size")).reset_index()
    g = per_space.groupby(["date", "tslot"]).agg(rate=("label", "mean"), n_obs=("n", "sum"),
                                                 weather=("weather", lambda w: w.mode().iloc[0]),
                                                 spaces=("slot", "nunique")).reset_index()
    return g.rename(columns={"tslot": "slot"}).assign(series=CNR_SERIES)


def build() -> pd.DataFrame:
    d = pd.concat([pklot_slots(), cnr_slots()], ignore_index=True)
    d["date"] = pd.to_datetime(d.date)
    d["dow"] = d.date.dt.day_of_week
    d = d.sort_values(["series", "date", "slot"]).reset_index(drop=True)
    d["date"] = d.date.dt.strftime("%Y-%m-%d")
    return d[["series", "date", "dow", "slot", "rate", "n_obs", "spaces", "weather"]]


def main():
    d = build()
    C.PROCESSED.mkdir(parents=True, exist_ok=True)
    d.to_csv(OUT, index=False)
    summary = {s: {"days": int(g.date.nunique()), "first_day": g.date.min(), "last_day": g.date.max(),
                   "slots": int(len(g)), "first_slot_min": int(g.slot.min()), "last_slot_min": int(g.slot.max()),
                   "mean_rate": round(float(g.rate.mean()), 4)} for s, g in d.groupby("series")}
    (C.REPORTS / "phase7").mkdir(parents=True, exist_ok=True)
    (C.REPORTS / "phase7" / "dataset_summary.json").write_text(json.dumps(summary, indent=2))
    for s, v in summary.items():
        print(s, v)


if __name__ == "__main__":
    main()
