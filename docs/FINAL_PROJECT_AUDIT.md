# Smart Parking AI — Final project audit

Audit date: 2026-12-16. Machine: Windows 11, Python 3.13.2, Node 22.14 / npm 10.9,
PostgreSQL 18.6, CPU only (AMD Ryzen 3 3250U, 6 GB RAM).

**Rule used in this report:** a claim marked **Verified** was checked during this
audit by running it. A claim marked **Not verified** was not run, and the reason is
given. All metrics are copied from the saved evaluation files
(`ai/reports/phase5/results/*/metrics.json`, `ai/models/detection_metrics_summary.json`,
`ai/models/forecast_metrics_summary.json`). The audit compared them by script with
the numbers in `README.md` and `docs/AI.md`, and they matched.

---

## 1. Summary

| Area | Result |
|---|---|
| Install from scratch (fresh copy, new virtual environments, fresh `npm install`) | **Verified.** The database setup script was run afterwards by the project author and checked (§9) |
| Backend tests | **103 passed** |
| AI tests | **69 passed, 0 skipped** (full tree); **55 passed, 14 skipped, 0 failed** (fresh copy, no datasets) |
| Frontend tests / lint / build | **43 passed**; lint clean; build OK |
| End-to-end, real browser, full stack | **38 / 38 steps passed** |
| Classifier restoration | **Verified:** byte-identical (same SHA-256) to the deployed file |
| YOLO weights download | **Verified:** README URLs give the exact files used (same size and SHA-256) |
| Missing model files | **Verified:** clear, actionable messages (two messages improved during this audit) |
| Secrets | **Verified:** no secret value in any project file outside the `.env` files; templates hold placeholders only |

Problems found and fixed during the audit are listed in §8.

---

## 2. Completed features

All of these run in the end-to-end browser test (§3), except where noted.

**Client**
* Register and log in (JWT). Protected pages redirect to the login page.
* Map of the car parks (Leaflet / OpenStreetMap), with search, sorting by distance and a "free spaces only" filter.
* Live availability (free / occupied / reserved), refreshed every 30 s, with prices and opening hours.
* "Recommended for you": the top 3 car parks, with an explained score ("Why?") and a choice of priority.
* Booking a specific space on a plan, with the price shown before confirming. Double booking is blocked by a PostgreSQL exclusion constraint.
* Forecast chart of occupancy for a chosen day (car parks linked to a recorded camera).
* Current reservation with a countdown, history, cancellation, profile and vehicles.

**Administrator**
* Dashboard (counts, revenue, charts with table views) and a live monitor of every space.
* Create, edit and delete car parks, spaces (bulk creation and camera outlines), users and reservations.
* AI detection on an image or video, with the trained classifier or pretrained YOLO. Results can be applied to live statuses; every run goes into a history.
* Predictions page: interactive forecast chart, table view, measured evaluation.
* Cameras: creating a car park from a PKLot camera layout.

**Backend and database**
* FastAPI, 62 documented endpoints (`docs/API_REFERENCE.md`, generated).
* Alembic migrations to head `0003`: foreign keys, check constraints, exclusion constraint, trigger, views.
* A least-privilege database role. Seed script, plus `--sample-activity`, `--remove-sample-activity` and `--remove-e2e-accounts`.

**AI module (separate service, port 8001, API key)**
* Phase 4: indexing, integrity checks and leak-free splits of PKLot and CNRPark+EXT.
* Phase 5: two classifiers trained and tested (mAlexNet, MobileNetV3-Small); MobileNetV3-Small deployed.
* Phase 6: whole-image detection compared on PKLot test days (trained classifier vs pretrained YOLO11s, tuned on validation days).
* Phase 7: occupancy forecasters trained, selected on validation and tested; B1 deployed.
* Recommendation score combining distance, free spaces, price and forecast. Components that cannot be computed are dropped and the response says so.

**Documentation**
* README, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, `docs/DATABASE_SCHEMA.md` (generated), `docs/API.md`, `docs/API_REFERENCE.md` (generated), `docs/AI.md`, screenshots.
* Script-generated reports for Phases 4–7 in `ai/reports/`.

---

## 3. Test results (measured 2026-12-16)

| Suite | Command | Result |
|---|---|---|
| Backend (real PostgreSQL test database; schema rebuilt by the migrations) | `cd backend; .venv\Scripts\python -m pytest` | **103 passed**, 1 warning (a deprecation warning from the Starlette test client, not from project code) |
| AI module + AI service | `cd ai; .venv\Scripts\python -m pytest` | **69 passed, 0 skipped** |
| AI module, fresh copy without `ai/data/` | same | **55 passed, 14 skipped, 0 failed**. The skips are the data-dependent checks, each with its reason |
| Frontend unit / component | `cd frontend; npm test` | **43 passed** (5 files) |
| Frontend lint | `npm run lint` | exit code 0 |
| Frontend production build | `npm run build` | built OK |
| End-to-end (Playwright, Chromium; backend + AI service + Vite running) | `cd frontend; node e2e/smoke.mjs <dir>` | **38 / 38 steps passed**, no browser console errors. Test account removed afterwards with `python -m app.seed --remove-e2e-accounts` (1 account, 2 reservations) |
| API documentation freshness | part of the backend and AI suites (`test_api_docs.py`) | passed: the generated docs match the running code |

The fresh-copy backend run (new virtual environment, existing database) also gave
**103 passed**, and the fresh-copy frontend gave **43 passed**, with lint clean, build
OK and 0 npm vulnerabilities.

**Integration verified by the end-to-end test:**
* frontend → backend (JWT, booking, admin pages);
* backend → PostgreSQL (reservations, constraints, live statuses);
* backend → AI service (classifier and YOLO detection on real images, forecast chart, recommendations);
* the API refusing admin endpoints to a client (403);
* mobile layouts (390 px).

---

## 4. Model performance (measured; from the saved evaluation files)

### 4.1 Space classifier — Phase 5 test set (71,819 patches, used once)

| Model | Accuracy | Precision | Recall | F1 | Errors |
|---|---:|---:|---:|---:|---:|
| mAlexNet | 98.59 % | 97.90 % | 99.28 % | 98.58 % | 1,014 |
| **MobileNetV3-Small (deployed)** | **99.84 %** | **99.80 %** | **99.87 %** | **99.83 %** | **118** |

| MobileNetV3-Small by test set | n | Accuracy | F1 | Errors |
|---|---:|---:|---:|---:|
| CNR-EXT | 31,819 | 99.77 % | 99.80 % | 73 |
| PKLot | 40,000 | 99.89 % | 99.87 % | 45 |

In this audit, the metrics test recomputed these numbers from the saved per-patch
predictions (`test_phase5_results.py`), and they matched.

### 4.2 Whole-image detection — Phase 6 (450 PKLot test images, 25,073 spaces)

| Method | Accuracy | Precision | Recall | F1 | Exact count | Count MAE | Median time / image |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Trained classifier (used by the app)** | 99.90 % | 99.91 % | 99.89 % | 99.90 % | 95.56 % | 0.06 | 214 ms |
| YOLO11s pretrained (1280 px, conf 0.05, coverage 0.4, chosen on validation days) | 90.76 % | 99.70 % | 81.91 % | 89.93 % | 57.78 % | 5.14 | 1,460 ms |

YOLO's weakest car park is PUCPR, with a recall of 68.97 %. YOLO was **not trained by
us**: these are the pretrained COCO weights.

### 4.3 Occupancy forecast — Phase 7 test days (MAE in percentage points)

| Model | Validation MAE | Test MAE | Test MAE, hours shown by the app |
|---|---:|---:|---:|
| B0 car park × slot | 26.69 | 32.12 | 31.77 |
| **B1 car park × day type × slot (deployed)** | **15.31** | **17.08** | **16.71** |
| B2 car park × weekday × slot | 16.67 | 19.16 | 18.91 |
| GBM | 15.36 | 16.55 | 16.73 |
| GBM + weather | 15.96 | 17.73 | 17.50 |

* **Why B1 is deployed:** it has the lowest validation MAE among the models usable
  at prediction time; weather is not known ahead. GBM is 0.5 pp better on the test
  set, but the test set was not used to choose the model. You confirmed B1 earlier.
* **B1 test MAE per car park:** CNR-EXT 1.98, PUCPR 11.99, UFPR04 32.69, UFPR05 17.99.

---

## 5. Installation instructions — what was verified

The audit used a fresh copy of the project with the `.gitignore` rules applied
(324 files, 65 MB). It created new virtual environments and ran a fresh `npm install`
in that copy, then followed the README.

### 5.1 Verified

| Step | Result |
|---|---|
| `backend`: `python -m venv .venv`, `pip install -r requirements.txt` | OK, `pip check` clean |
| `alembic upgrade head` / `alembic current` | `0003 (head)` |
| `python -m app.seed` | OK and idempotent (re-run creates nothing new) |
| `ai`: `pip install -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu` | OK, `pip check` clean. torch 2.15.0+cpu, torchvision 0.29.2+cpu, ultralytics 8.4.243, scikit-learn 1.10.0, OpenCV 5.1.0 |
| `python -m smartpark_ai.export_classifier` (restore the classifier) | Recreated `models/occupancy_mobilenet_v3_small.pt` from the committed checkpoint `ai/reports/phase5/runs/main_mobilenet_v3_small/best.pt`. **Same SHA-256** as the deployed file |
| YOLO download (README URLs, Ultralytics release v8.4.0) | `yolo11s.pt` 19,313,732 bytes and `yolo11n.pt` 5,613,764 bytes. **Same SHA-256** as the files used in Phase 6 |
| Starting the AI service from the fresh copy and running detection on a real UFPR05 test-day sample | classifier: 4 / 40 occupied, YOLO: 4 / 40, official labels: 4 / 40. Both agree with the labels on 40 / 40 spaces. Forecast endpoint: 200 |
| `frontend`: `npm install`, `npm test`, `npm run lint`, `npm run build` | 0 vulnerabilities, 43 passed, clean, OK |

### 5.2 Not verified

* **`database/setup_database.py` on an empty PostgreSQL.** The script was run
  successfully on the existing installation (§9), where both databases already
  existed. Its branch that *creates* the databases was not exercised, because that
  would have required deleting the existing databases.
* **Operating systems other than Windows.** The README commands are written for
  PowerShell; no other OS was tried.
* **Full retraining from the raw datasets** (about 13 GB, and hours of CPU
  training). It was not repeated in this audit. The original runs, logs and reports
  are in `ai/reports/`, and the classifier is restored from the committed checkpoint
  instead.

### 5.3 Missing model files (tested by moving each file away in the fresh copy)

| Missing file | Behaviour | Verdict |
|---|---|---|
| `ai/.env` or a short key | Service refuses to start: `AI_SERVICE_API_KEY is missing or too short (set it in ai/.env, min. 24 characters)` | clear |
| `occupancy_mobilenet_v3_small.pt` | Service refuses to start: `occupancy classifier file missing: <path>. Restore it from the committed Phase 5 checkpoint with python -m smartpark_ai.export_classifier (from ai/), or retrain (see README).` | clear (**improved in this audit**; it was a bare `FileNotFoundError`) |
| `yolo11s.pt` | The service starts and the classifier still works (200). `/info` reports `yolo.available: false`. `/detect` with YOLO returns **503**: `YOLO weights not found: <path>. Download them into ai/models/ from https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11s.pt` | clear (**download link added in this audit**) |
| `forecaster.json` / `.joblib` | The service starts. `/forecast/info` and `/forecast/{series}` return **503**: `occupancy forecaster not trained (run smartpark_ai.forecast.train_forecast)` | clear |
| AI service not running | The application still works. The AI pages show *AI service offline*, and recommendations fall back to distance, free spaces and price, and say so | documented. The offline path is covered by the backend tests; it was not re-run in the browser during this audit |

### 5.4 Environment variables

* **Every setting the code reads is now documented** in the README *Configuration*
  section, by comparing `backend/app/core/config.py` and `ai/service/settings.py`
  with the templates and the README.
* **Settings documented during this audit.** Seven optional backend settings with
  defaults were missing from the docs: `AI_SERVICE_TIMEOUT_S`,
  `MAX_RESERVATION_HOURS`, `MAX_ADVANCE_BOOKING_DAYS`, `MEDIA_DIR`, `MAX_UPLOAD_MB`,
  `APP_NAME` and `ENVIRONMENT`. The first five are now also in
  `backend/.env.example`, as commented lines. `ENVIRONMENT` is a label the code does
  not use.
* **Templates hold placeholders only** (`CHANGE_ME…` or empty):
  `backend/.env.example`, `ai/.env.example`, `frontend/.env.example`.
* **Secret-leak scan.** The values of the 8 secrets in `backend/.env` and `ai/.env`
  (passwords, the JWT key, the API key, the database URLs and their password parts)
  were loaded in memory and searched for in the 317 project files outside the venvs,
  `node_modules` and the data folders. None were found. No secret was printed.
* **The `.env` files are git-ignored** (`.env`, `*.env.local`, `.env.*.local`, and
  since §9 also `.env.*` except `.env.example`). The Git repository and its history
  were checked after the first commit (§9).

---

## 6. Known limitations

**Evaluation scope**
* **Same cameras in training and test.** The results measure generalisation across days and weather, not to a new camera. No cross-dataset experiment was run.
* **CNR-EXT whole-image detection not evaluated.** Its per-camera space coordinates are not in the downloaded archives, and cnrpark.it gave a TLS certificate error.
* **One training run per model** (seed 42); variance across seeds was not measured.
* **mAlexNet may be under-trained:** its best validation score was at the last epoch (10).

**Detection**
* **YOLO11s is pretrained, not fine-tuned.** Its recall is low on small or partly hidden cars (PUCPR 68.97 %). Its chosen confidence (0.05) is at the edge of the search grid.
* **Space outlines must match the camera.** A new camera needs its outlines drawn and uploads from the same viewpoint.
* **UFPR04's camera moved during the dataset;** the app uses one fixed layout per camera.

**Forecast**
* **Typical days only:** a typical weekday or weekend of short, old periods (2012–2013 PKLot; CNR-EXT 2015–2016).
* **Only for the 4 recorded car parks,** with no holidays or events. UFPR04 has the largest error (32.7 pp), partly from a holiday period and the moved camera.

**Platform**
* **A single application time zone** (`APP_TIMEZONE`).
* **CPU only;** speeds are for a low-end laptop CPU. Only Windows was tested.
* **The map needs internet access** for OpenStreetMap tiles.

---

## 7. Remaining tasks and unfinished experiments

**To finish delivery**
1. ~~Run `database/setup_database.py`~~: **done** (§9). Only its create-from-empty branch remains unexercised (§5.2).
2. ~~Initialise Git and check for `.env` files~~: **done** (§9).

**Experiments not done**
3. **Cross-dataset experiment** (train on one dataset, test on the other) to measure performance on unseen cameras.
4. **MetaPKLot:** not downloaded, because its licence is listed as "other" and was not cleared.
5. **CNR-EXT whole-image detection,** if the official space coordinates become reachable.
6. **Several seeds** per classifier, to report means and spread.
7. **Fine-tuning YOLO** on PKLot boxes, and widening its confidence grid below 0.05.
8. **Calendar features (holidays) for the forecaster,** and longer histories.
9. **Longer training of mAlexNet,** to confirm it had converged.

**Not done on other platforms**
10. **Installation on Linux or macOS** (shell commands differ).

---

## 8. Changes made during this audit

Only documentation, tests and error messages were changed; no working behaviour
changed. All suites were re-run after the changes (§3).

| File | Change | Why |
|---|---|---|
| `ai/tests/test_phase5_results.py` | Skip `test_every_test_patch_predicted_with_true_label` when `ai/data/processed/` is missing | On a fresh copy it **failed** (2 failures) instead of skipping, contradicting the README |
| `ai/service/app.py` | Check the classifier files at start-up and raise a message that names the restore command | Before, the service failed with a bare `FileNotFoundError` |
| `ai/smartpark_ai/inference/vehicles.py` | Add the download URL to the missing-weights message | Make the 503 actionable |
| `README.md` | Correct the classifier row: it is restorable with `export_classifier`, not only "copied from the project archive"; add that command to the install steps; add the missing optional settings; add a troubleshooting row; record the fresh-copy AI test result | Inaccurate or incomplete |
| `docs/AI.md` | Same classifier-restoration correction | Inaccurate |
| `backend/.env.example` | Add commented optional settings with their defaults | Undocumented settings |
| `.gitignore` | Add `.env.*` and `!.env.example` (committed as `4a0d411`) | Backup copies such as `.env.bak` were not ignored |

---

## 9. Local setup completion (2026-12-16)

### 9.1 PostgreSQL setup script

**Run by the project author** (`database/setup_database.py`; it needs the
PostgreSQL superuser password). The script reported:

* role `smart_parking_app`: password reset;
* databases `smart_parking` and `smart_parking_test`: already existed (kept, not recreated);
* `btree_gist` enabled on both databases;
* `backend/.env` regenerated. The database password is new; the other secrets were
  kept by the script.

**Then checked by running**, with the regenerated `backend/.env` (no values were
displayed or written anywhere):

| Check | Result |
|---|---|
| Connection to `smart_parking` and `smart_parking_test` with the new credentials | both OK, as `smart_parking_app`, which is **not a superuser** |
| `btree_gist` extension | installed in both databases |
| Existing data preserved in `smart_parking` | 16 users, 5 car parks, 2,802 reservations still present |
| `alembic current` | `0003 (head)` |
| `python -m app.seed` | idempotent: everything "already exists" |
| Backend test suite | **103 passed** |

### 9.2 Git repository

| Check | Result |
|---|---|
| Repository | initialised by the project author; commits `6e92613` (initial) and `4a0d411` (`.gitignore`); **no remote** (nothing pushed) |
| `.env` files | `backend/.env` and `ai/.env` are ignored and not tracked; the three `.env.example` templates are tracked |
| Rule test | `.env.bak`, `.env.backup` and `.env.production.local` are ignored |
| Secret values in history | the 8 secret values (loaded in memory, never printed) were searched for in every object of the history (318) and in the commit messages: **none found**. This scan ran before the database password was reset; the new password exists only in `backend/.env`, which has never been tracked |
| Largest tracked file | 18 MB (a training checkpoint), below GitHub's 100 MB limit |

### 9.3 Restarting the three services

* **Stop and restart.** All three services were stopped (ports 8000, 8001 and 5173
  confirmed free), then started with the README commands. All three answered their
  health checks within 6 seconds.
* **Connections between the services** (verified):
  * frontend proxy → backend: admin login 200;
  * backend → AI service: classifier loaded, forecaster 200;
  * backend → PostgreSQL: car parks listed.
* **Windows note.** Stopping `npm run dev` may leave a `node … vite` process holding
  port 5173. Stop it before restarting the frontend.
