# Phase 7 — Occupancy prediction from real dataset time series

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
| CNR-EXT (Pisa) | 2015-11-12 → 2016-02-12 | 23 | 472 | 07:00–18:00 | 07:00–17:00 | 17 / 3 / 3 |
| PKLot PUCPR | 2012-09-11 → 2012-11-20 | 36 | 773 | 05:00–19:30 | 06:00–18:00 | 26 / 5 / 5 |
| PKLot UFPR04 | 2012-12-07 → 2013-01-29 | 30 | 666 | 07:30–21:00 | 09:00–20:30 | 22 / 4 / 4 |
| PKLot UFPR05 | 2013-02-22 → 2013-04-16 | 33 | 723 | 06:00–18:30 | 06:00–18:30 | 23 / 5 / 5 |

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
  on validation among 96 combinations (chosen: learning rate 0.1,
  31 leaves, 400 iterations, L2 0.0, loss squared_error,
  weekday/weekend only). A GBM using the observed weather is
  reported for analysis only: the app cannot know the weather of a future day.
* **Selection on validation only**, then refit on train + validation and a single
  evaluation on the test days.

## 3. Results

Error in percentage points (pp) of occupancy: MAE 10 pp means the predicted share
is 10 points away from the measured one on average.

| Model | Val MAE | Test MAE | Test RMSE | Test bias | CNR-EXT (Pisa) MAE | PKLot PUCPR MAE | PKLot UFPR04 MAE | PKLot UFPR05 MAE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B0 car park × slot | 26.69 | 32.12 | 38.21 | -3.75 | 28.4 | 26.1 | 47.8 | 27.3 |
| B1 car park × day type × slot — **deployed** | 15.31 | 17.08 | 26.14 | -9.93 | 2.0 | 12.0 | 32.7 | 18.0 |
| B2 car park × weekday × slot | 16.67 | 19.16 | 28.84 | -9.11 | 2.4 | 12.0 | 39.7 | 19.1 |
| GBM | 15.36 | 16.55 | 25.15 | -10.43 | 2.0 | 10.5 | 32.6 | 18.0 |
| GBM + weather | 15.96 | 17.73 | 27.86 | -12.27 | 4.0 | 12.6 | 32.2 | 19.0 |

**Deployed: B1 car park × day type × slot**, the lowest validation error among models usable at
prediction time. Its validation MAE (15.31 pp) and the tuned GBM's
(15.36 pp) are practically tied; on the test days the GBM is
0.53 pp better. The choice is not
revised after seeing the test results, which would leak the test set into model selection.

Test MAE counted only on the hours the app actually serves (372 of 401 test slots):
B0 31.77 pp, B1 16.71 pp, B2 18.91 pp, GBM 16.73 pp, GBM + weather 17.50 pp. The short spikes
of B1 to 100 % in the figure below are at 19:30 on PUCPR weekend days, an evening slot
with no weekend training data (fallback to the car park × slot average); it lies outside the
served hours, so the app never shows it.

![test days](fig_test_days.png)

![error per car park](fig_mae.png)

### Why UFPR04 is hard

UFPR04's period covers the end-of-year holiday period (late December to mid-January). On 9 of its
22 weekdays the lot is below 35 % occupied (mean 12 %), against a mean
of 90 % on the 13 other weekdays. Its test days are normal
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
