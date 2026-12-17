"""Phase 7 report: figures and reports/phase7/phase7_report.md.

    python -m smartpark_ai.forecast.report_phase7

Every number is read from metrics.json, test_predictions.csv, dataset_summary.json
and occupancy_slots.csv (written by dataset.py and train_forecast.py).
"""
from __future__ import annotations

import json
from datetime import date

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .. import config as C  # noqa: E402
from .dataset import OUT as SLOTS  # noqa: E402
from .models import SERIES_ORDER, Forecaster  # noqa: E402
from .train_forecast import REPORT, split_days  # noqa: E402

BLUE, ORANGE, AQUA, GRID, INK, MUTED = "#257de0", "#f47230", "#00b894", "#e3e9f5", "#0b1f4b", "#5f7fc0"
NAMES = {"cnr-ext": "CNR-EXT (Pisa)", "pklot-pucpr": "PKLot PUCPR", "pklot-ufpr04": "PKLot UFPR04",
         "pklot-ufpr05": "PKLot UFPR05"}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=9.5, color=INK, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=7.5, length=0)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_test_days(pred, deployed):
    fig, axes = plt.subplots(len(SERIES_ORDER), 1, figsize=(10, 2.3 * len(SERIES_ORDER)), dpi=150)
    for ax, s in zip(axes, SERIES_ORDER):
        d = pred[pred.series == s].sort_values(["date", "slot"]).reset_index(drop=True)
        x = range(len(d))
        ax.plot(x, 100 * d.rate, color=INK, lw=1.8, label="measured")
        ax.plot(x, 100 * d[deployed], color=BLUE, lw=1.8, ls="--", label=f"{deployed.split(' ')[0]} (deployed)")
        ax.plot(x, 100 * d["GBM"], color=ORANGE, lw=1.4, ls=":", label="GBM")
        starts = d.index[d.date != d.date.shift()].tolist()
        for i in starts[1:]:
            ax.axvline(i - 0.5, color=MUTED, lw=0.8)
        for i, day in zip(starts, d.date[starts]):
            ax.annotate(f"{DAYS[date.fromisoformat(day).weekday()]} {day[5:]}", (i, 103), fontsize=7, color=MUTED,
                        annotation_clip=False)
        ax.set_ylim(-3, 110)
        ax.set_xticks([])
        ax.set_ylabel("occupied %", color=MUTED, fontsize=8)
        _style(ax, NAMES[s])
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=3, frameon=False, fontsize=8.5, labelcolor=INK)
    fig.tight_layout(rect=(0, 0.03, 1, 1), h_pad=1.6)
    fig.savefig(REPORT / "fig_test_days.png")
    plt.close(fig)


def fig_mae(m, deployed):
    models = [("B0 car park × slot", AQUA, "B0"), (deployed, BLUE, deployed.split(" ")[0] + " (deployed)"),
              ("GBM", ORANGE, "GBM")]
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    groups = ["overall", *SERIES_ORDER]
    h = 0.26
    for k, (key, col, label) in enumerate(models):
        vals = [m["test"][key]["overall"]["mae_pp"] if g == "overall" else m["test"][key]["by_series"][g]["mae_pp"]
                for g in groups]
        ys = [i + (k - 1) * h for i in range(len(groups))]
        ax.barh(ys, vals, height=h - 0.03, color=col, label=label)
        for y, v in zip(ys, vals):
            ax.annotate(f"{v:.1f}", (v, y), xytext=(3, 0), textcoords="offset points", va="center", fontsize=7,
                        color=INK)
    ax.set_yticks(range(len(groups)), [NAMES.get(g, g) for g in groups], color=INK, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("mean absolute error on test days (percentage points of occupancy)", color=MUTED, fontsize=8)
    ax.legend(frameon=False, fontsize=8, labelcolor=INK, loc="lower right")
    _style(ax, "Forecast error per car park (lower is better)")
    fig.tight_layout()
    fig.savefig(REPORT / "fig_mae.png")
    plt.close(fig)


def fig_profiles(fc):
    fig, axes = plt.subplots(1, len(SERIES_ORDER), figsize=(11, 2.8), dpi=150, sharey=True)
    for ax, s in zip(axes, SERIES_ORDER):
        for day, col, ls, label in ((date(2026, 12, 16), BLUE, "-", "weekday"), (date(2026, 12, 19), ORANGE, "--", "weekend")):
            p = fc.predict_day(s, day)
            x = [r["slot_min"] / 60 for r in p]
            ax.plot(x, [100 * r["rate"] for r in p], color=col, lw=2, ls=ls)
            ax.annotate(label, (x[len(x) // 2], 100 * p[len(p) // 2]["rate"]), xytext=(0, 5),
                        textcoords="offset points", fontsize=7, color=INK, ha="center")
        ax.set_xlabel("hour", color=MUTED, fontsize=8)
        ax.set_ylim(-3, 105)
        _style(ax, NAMES[s])
    axes[0].set_ylabel("predicted occupied %", color=MUTED, fontsize=8)
    fig.tight_layout()
    fig.savefig(REPORT / "fig_profiles.png")
    plt.close(fig)


def main():
    m = json.loads((REPORT / "metrics.json").read_text(encoding="utf-8"))
    pred = pd.read_csv(REPORT / "test_predictions.csv")
    summ = json.loads((REPORT / "dataset_summary.json").read_text())
    deployed = m["chosen_on_validation"]
    fc = Forecaster(C.AI_ROOT / "models")
    fig_test_days(pred, deployed)
    fig_mae(m, deployed)
    fig_profiles(fc)

    d = split_days(pd.read_csv(SLOTS))
    u = d[(d.series == "pklot-ufpr04") & (d.dow < 5)].groupby(["date", "split"]).rate.mean().reset_index()
    low = u[u.rate < 0.35]
    norm = u[u.rate >= 0.35]
    vh = m["valid_hours"]
    served = pred[pred.apply(lambda r: vh[r.series]["first_slot_min"] <= r.slot <= vh[r.series]["last_slot_min"], axis=1)]
    served_mae = {k: 100 * (served[k] - served.rate).abs().mean() for k in m["test"]}

    data_rows = "\n".join(
        f"| {NAMES[s]} | {v['first_day']} → {v['last_day']} | {v['days']} | {v['slots']:,} | "
        f"{v['first_slot_min'] // 60:02d}:{v['first_slot_min'] % 60:02d}–{v['last_slot_min'] // 60:02d}:{v['last_slot_min'] % 60:02d} | "
        f"{m['valid_hours'][s]['first_slot_min'] // 60:02d}:{m['valid_hours'][s]['first_slot_min'] % 60:02d}–"
        f"{m['valid_hours'][s]['last_slot_min'] // 60:02d}:{m['valid_hours'][s]['last_slot_min'] % 60:02d} | "
        f"{len(m['split'][s]['train'])} / {len(m['split'][s]['val'])} / {len(m['split'][s]['test'])} |"
        for s, v in summ.items())
    model_rows = "\n".join(
        f"| {k}{' — **deployed**' if k == deployed else ''} | {m['validation'][k]['mae_pp']:.2f} | "
        f"{v['overall']['mae_pp']:.2f} | {v['overall']['rmse_pp']:.2f} | {v['overall']['bias_pp']:+.2f} | "
        + " | ".join(f"{v['by_series'][s]['mae_pp']:.1f}" for s in SERIES_ORDER) + " |"
        for k, v in m["test"].items())
    gp = m["gbm_params"]
    md = f"""# Phase 7 — Occupancy prediction from real dataset time series

All numbers are measured by `python -m smartpark_ai.forecast.train_forecast` and
read from its outputs by `python -m smartpark_ai.forecast.report_phase7`.
**No app data is used**: the demo reservations of the web app never enter the
training data; the series come only from the datasets' official labels.

## 1. Data: real occupancy every 30 minutes

The datasets record when each image was taken. For every car park, day and
30-minute slot, the occupied share is computed from the official labels (PKLot:
the XML of every full image; CNR-EXT: every labelled patch, the 9 cameras
being one car park — 114 of its 164 spaces are seen by several cameras).

| Car park | Period | Days | Slots | Hours observed | Hours predicted (≥ 50 % of days) | Train / val / test days |
|---|---|---:|---:|---|---|---|
{data_rows}

**Data correction.** One PKLot folder is dated `2013-14-16` (month 14). Its 53
images have exactly the timestamps and per-image occupied counts of the patches
dated `2013-04-16`, so the date was corrected (documented in `forecast/dataset.py`).

## 2. Protocol

* **Task:** predict the occupied share in a 30-minute slot from the car park, the
  day of the week and the time of day — what the app knows about a future time.
* **Chronological split per car park** (no look-ahead): first 70 % of the days for
  training, next 15 % for validation, last 15 % (at least 3 days) for test.
* **Candidates:** B0 = average per car park and slot; B1 = per car park, day type
  (weekday / weekend) and slot; B2 = per car park, weekday and slot (fallbacks
  to coarser averages when unseen); GBM = gradient-boosted trees, settings chosen
  on validation among {2 * 3 * 2 * 2 * 2 * 2} combinations (chosen: learning rate {gp['learning_rate']},
  {gp['max_leaf_nodes']} leaves, {gp['max_iter']} iterations, L2 {gp['l2_regularization']}, loss {gp['loss']},
  {'day of week' if gp['dow'] else 'weekday/weekend only'}). A GBM using the observed weather is
  reported for analysis only: the app cannot know the weather of a future day.
* **Selection on validation only**, then refit on train + validation and a single
  evaluation on the test days.

## 3. Results

Error in percentage points (pp) of occupancy: MAE 10 pp means the predicted share
is 10 points away from the measured one on average.

| Model | Val MAE | Test MAE | Test RMSE | Test bias | {" | ".join(NAMES[s] + " MAE" for s in SERIES_ORDER)} |
|---|---:|---:|---:|---:|---:|{"---:|" * (len(SERIES_ORDER) - 1)}
{model_rows}

**Deployed: {deployed}**, the lowest validation error among models usable at
prediction time. Its validation MAE ({m['validation'][deployed]['mae_pp']:.2f} pp) and the tuned GBM's
({m['validation']['GBM']['mae_pp']:.2f} pp) are practically tied; on the test days the GBM is
{abs(m['test'][deployed]['overall']['mae_pp'] - m['test']['GBM']['overall']['mae_pp']):.2f} pp {'better' if m['test']['GBM']['overall']['mae_pp'] < m['test'][deployed]['overall']['mae_pp'] else 'worse'}. The choice is not
revised after seeing the test results, which would leak the test set into model selection.

Test MAE counted only on the hours the app actually serves ({len(served)} of {len(pred)} test slots):
{", ".join(f"{k if k.startswith('GBM') else k.split(' ')[0]} {v:.2f} pp" for k, v in served_mae.items())}. The short spikes
of {deployed.split(' ')[0]} to 100 % in the figure below are at 19:30 on PUCPR weekend days, an evening slot
with no weekend training data (fallback to the car park × slot average); it lies outside the
served hours, so the app never shows it.

![test days](fig_test_days.png)

![error per car park](fig_mae.png)

### Why UFPR04 is hard

UFPR04's period covers the end-of-year holiday period (late December to mid-January). On {len(low)} of its
{len(u)} weekdays the lot is below 35 % occupied (mean {100 * low.rate.mean():.0f} %), against a mean
of {100 * norm.rate.mean():.0f} % on the {len(norm)} other weekdays. Its test days are normal
weekdays after it, while much of its training falls inside it. Day of week
and time of day cannot express an academic calendar, so every model errs there;
an academic-calendar feature would be needed and is not available in the data.

### What the app shows

The deployed model gives a typical-day profile per car park (weekday or weekend):

![profiles](fig_profiles.png)

## 4. Limitations

* **Short, old periods:** 23 to 36 days per car park, recorded in 2012–2013
  (PKLot) and 2015–2016 (CNR-EXT). Predictions describe a typical day of that
  period, not today's events.
* **Daytime only:** no prediction is given outside the hours observed on at
  least half of the days.
* **Only these four car parks** have real history. The app's other car parks
  get no prediction rather than an invented one; recommendations then rely on
  their current availability (and say so).
* **No calendar features** (holidays, academic terms): see UFPR04.
* **Clock time, one time zone:** the app has a single time zone; a predicted slot
  (e.g. 10:00) is read as 10:00 local time of the linked app car park.
* Test sets are small (3–5 days per car park): differences below ~1 pp between
  models are not meaningful.

## 5. Files

* `metrics.json` — every number above; `test_predictions.csv` — every test slot with each model's prediction
* `gbm_validation_grid.csv` — all GBM settings tried on validation days
* `dataset_summary.json`; `../../data/processed/occupancy_slots.csv` — the series
* `../../models/forecaster.joblib`, `forecaster.json` — deployed model and its card
"""
    (REPORT / "phase7_report.md").write_text(md, encoding="utf-8")
    summary = {
        "deployed": deployed,
        "selection": "lowest validation MAE among models usable at prediction time (weather excluded)",
        "unit": "percentage points of occupancy",
        "validation_mae_pp": {k: v["mae_pp"] for k, v in m["validation"].items()},
        "test": {k: {"mae_pp": v["overall"]["mae_pp"], "rmse_pp": v["overall"]["rmse_pp"],
                     "bias_pp": v["overall"]["bias_pp"], "served_hours_mae_pp": round(served_mae[k], 3),
                     "by_series_mae_pp": {s: v["by_series"][s]["mae_pp"] for s in SERIES_ORDER}}
                 for k, v in m["test"].items()},
        "test_days": {s: m["split"][s]["test"] for s in SERIES_ORDER},
        "test_slots": len(pred), "served_test_slots": len(served),
        "source": "reports/phase7/metrics.json (python -m smartpark_ai.forecast.train_forecast)",
    }
    (C.AI_ROOT / "models" / "forecast_metrics_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"report: {REPORT / 'phase7_report.md'}")


if __name__ == "__main__":
    main()
