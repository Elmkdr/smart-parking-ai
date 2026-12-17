# AI module

The AI part of Smart Parking AI. It is separate from the web backend (`ai/`,
with its own virtual environment) and covers three capabilities:

| Capability | Model | Trained here? | Evaluated on |
|---|---|---|---|
| Is a parking space occupied? (from a camera image or video) | MobileNetV3-Small space classifier | **yes** | 71,819 test patches; 450 whole test images |
| Same, second method | YOLO11 vehicle detector + space coverage | no: COCO-pretrained, used as published | the same 450 test images |
| How full will a car park be? | profile model per car park, weekday/weekend and half-hour | **yes** | 401 half-hours on later, held-out days |
| Where should I park? | weighted, explained score (no learning) | — | tested for correctness (backend tests) |

The detailed reports are produced by scripts from the measured outputs; no
number in them is typed by hand:

* `ai/reports/phase4/dataset_report.md`: datasets, integrity checks, splits
* `ai/reports/phase5/phase5_report.md`: classifier training and test
* `ai/reports/phase6/phase6_report.md`: detection on whole images, YOLO comparison
* `ai/reports/phase7/phase7_report.md`: occupancy forecasting

How to rebuild everything is in the
[README](../README.md#rebuilding-the-ai-models-from-the-datasets).

## 1. Data

| Dataset | Content used | Licence |
|---|---|---|
| **PKLot** (de Almeida et al., 2015), UFPR, Brazil | 3 car parks (UFPR04, UFPR05, PUCPR), sunny / overcast / rainy days: 695,851 space patches + 12,417 whole images with XML space annotations | CC BY 4.0 |
| **CNRPark+EXT** (Amato et al., 2017), CNR Pisa, Italy | CNR-EXT: 9 cameras of one car park, 144,965 patches 150×150, official day splits, CSV with timestamps | ODbL 1.0 |
| MetaPKLot | — | not downloaded: licence "other", could not be verified |

**Integrity checks** (Phase 4) were run on the whole archives:
* every JPEG decoded;
* labels compared between the two official sources;
* exact duplicate files found by checksum.

**Excluded**, rather than guessed:
* 26 CNR-EXT patches whose two official labels disagree;
* 194 duplicate files that carry contradictory labels (the same PKLot image saved
  as both *Empty* and *Occupied*, and one black frame reused for 38 spaces).

**Kept:** 840,596 of 840,816 patches.

**Leak-free splits.** The unit is a **(dataset, camera, day)** group. A camera
photographs the same spaces every few minutes, so a random split would put
near-identical twins in training and test.
* CNR-EXT uses the authors' official days (15 train / 3 validation / 5 test days).
* PKLot days are shuffled (seed 42) within each car park and weather, then cut
  60 / 15 / 25 %.
* Checks, all 0: groups in two splits, calendar days in two splits, identical
  images in two splits.

**Training subsets.**
* Training uses 40,000 patches, balanced 50/50 between datasets and classes.
* Validation uses 8,000 patches, other days, same balance.
* The test sets keep the real class mix: all 31,819 CNR-EXT test patches, plus a
  sample of 40,000 PKLot test patches.

## 2. Space classifier (Phase 5)

**Two models, one protocol:**
* mAlexNet, trained from scratch: the compact network proposed with CNRPark.
* MobileNetV3-Small, fine-tuned from its ImageNet weights.

**Protocol:**
* Input: 128×128 RGB.
* Augmentation, training only: flip, ±10° rotation, crop, ±25 % brightness and contrast.
* AdamW with warm-up and cosine decay, at most 10 epochs, early stopping.
* The checkpoint is chosen by **validation F1**. The test sets are read once,
  after training: a guard in `train.py` refuses them.
* Training ran on a CPU-only laptop, reading images from disk in small batches.

| Model | Parameters | Training time | Test accuracy | Precision | Recall | F1 | Errors / 71,819 |
|---|---:|---:|---:|---:|---:|---:|---:|
| mAlexNet | 25,180 | 33 min | 98.59 % | 97.90 % | 99.28 % | 98.58 % | 1,014 |
| **MobileNetV3-Small** | 1,519,906 | 118 min | **99.84 %** | **99.80 %** | **99.87 %** | **99.83 %** | **118** |

MobileNetV3-Small is deployed (`ai/models/occupancy_mobilenet_v3_small.pt`, packaged by
`smartpark_ai.export_classifier` from the committed checkpoint
`reports/phase5/runs/main_mobilenet_v3_small/best.pt`; the `.pt` itself is git-ignored and
that command recreates it identically). The confusion matrices, and the results per
dataset, weather and camera, are in the Phase 5 report.

## 3. Detection on whole camera images (Phase 6)

The service receives a whole image and the outline of every space, and answers
*occupied* or *free* per space.

* **Method 1, trained classifier.** Each space is cut out of the image and
  classified.
  * The cut reproduces PKLot's own patch rule: the rotated rectangle is turned
    upright, then rotated a further 90° if it is wider than tall.
  * A test checks this on real images: the crops have exactly the official
    patch sizes, and a median pixel correlation above 0.99 with the official
    patches.
* **Method 2, pretrained YOLO11.** It detects cars, motorcycles, buses and trucks.
  * A space is occupied when one vehicle box covers enough of it.
  * The weights, input size, confidence and minimum coverage were chosen among
    168 configurations, on **117 validation-day images only**.
  * Chosen: `yolo11s.pt`, 1280 px, confidence ≥ 0.05, coverage ≥ 0.4.

Both methods were then run once on the **same 450 test-day images** (25,073
labelled spaces, equal weather mix). They were scored against the official XML
labels; spaces without a label are ignored, never counted as free.

| Method | F1 | Precision | Recall | Exact occupied count | Count error per image | Median time (CPU) |
|---|---:|---:|---:|---:|---:|---:|
| **MobileNetV3-Small (trained here)** | **99.90 %** | 99.91 % | 99.89 % | **95.56 %** | **0.06** | 214 ms |
| YOLO11s (COCO-pretrained) | 89.93 % | 99.70 % | 81.91 % | 57.78 % | 5.14 | 1,460 ms |

YOLO almost never invents a car, but it misses many: small and partly hidden
cars at PUCPR, where its recall is 68.97 %. The app therefore uses the classifier
by default, and labels YOLO as pretrained, not trained by us, everywhere.

**Videos** are handled by analysing evenly spaced frames. The result shows the
last frame and a timeline of the counts.

## 4. Occupancy prediction (Phase 7)

**Data.**
* Real occupancy every 30 minutes, computed from the datasets' own timestamps and
  official labels: PKLot full-image annotations, and CNR-EXT patches.
* The 9 CNR-EXT cameras form one car park; 114 of its 164 spaces are seen by
  several cameras.
* That gives 4 series: CNR-EXT, PUCPR, UFPR04 and UFPR05, recorded in 2012–2013
  and 2015–2016, 23 to 36 days each.
* One mis-dated PKLot folder (month "14") was corrected. The evidence: identical
  timestamps and counts in the correctly dated patches.
* The application's demo bookings are **never** used.

**Task and protocol.**
* The task is to predict the occupied share of a half-hour slot from what is known
  in advance: car park, day of week, time of day.
* Split by date, per car park: first 70 % of days for training, next 15 % for
  validation, last 15 % (at least 3 days) for test.
* Candidates:
  * averages per car park × slot (B0);
  * per car park × weekday/weekend × slot (B1);
  * per car park × day of week × slot (B2);
  * gradient-boosted trees (96 settings tuned on validation).
* A boosted model using the observed weather was trained for analysis only: the
  weather of a future day is not known.
* The model with the lowest **validation** error was deployed, then tested once.

| Model | Validation MAE | Test MAE | Test MAE, hours shown in the app |
|---|---:|---:|---:|
| B0 car park × slot | 26.69 pp | 32.12 pp | 31.77 pp |
| **B1 car park × day type × slot (deployed)** | **15.31 pp** | **17.08 pp** | **16.71 pp** |
| B2 car park × day of week × slot | 16.67 pp | 19.16 pp | 18.91 pp |
| Gradient-boosted trees | 15.36 pp | 16.55 pp | 16.73 pp |
| Gradient-boosted trees + weather (analysis only) | 15.96 pp | 17.73 pp | 17.50 pp |

pp = percentage points of occupancy.

* **Per car park (B1):** CNR-EXT 2.0, PUCPR 12.0, UFPR04 32.7, UFPR05 18.0.
* **UFPR04:** its training period is mostly the end-of-year holidays (on 9 of 22
  weekdays the car park is under 35 % full), while its test days are normal
  weekdays. Day and time cannot express a calendar.
* **B1 versus boosting:** on test, boosting is 0.53 pp better. The choice was not
  changed after seeing the test results, to keep the test honest. With 3–5 test
  days per car park, such a difference is not meaningful.

**In the application.**
* Forecasts are given only within the hours recorded on at least half of the
  days, for car parks linked to one of the 4 recorded series.
* The app reads a slot time as local clock time in its single time zone.
* Served forecasts are stored in `ai_predictions`.

## 5. Recommendation

For an arrival time and an optional position, every active car park that is
open then gets four components in [0, 1]:

| Component | Formula | Default weight |
|---|---|---:|
| distance | 1 / (1 + km / 2) | 0.40 |
| free now | free spaces / spaces | 0.30 |
| price | cheapest hourly rate among candidates / this rate | 0.15 |
| predicted availability | 1 − predicted occupied share at the arrival time | 0.15 |

`score = Σ weight × component / Σ weights of the available components`.

A component that cannot be computed is left out, and the remaining weights are
rescaled. This happens with no position, or with no forecast for that car park
or time. The response lists the missing components, and the "Why?" panel in the
application shows each component's points.

## 6. Limitations (summary)

* **No new car park.** Test images and days come from the same cameras as
  training: the results measure generalisation across days and weather, not to
  a new camera. A cross-dataset experiment has not been run.
* **Outlines must match.** Detection needs each space's outline in the camera's
  image. For a new camera, the outlines must be drawn, and the uploaded images
  taken from the same viewpoint.
* **No CNR-EXT detection test.** CNR-EXT whole-image detection could not be
  evaluated: its per-camera space coordinates are not in the downloaded archives,
  and the official site could not be reached (TLS certificate error).
* **Moved camera.** UFPR04's camera was moved during the dataset; the app uses one
  fixed layout per camera.
* **Typical days, not events.** Forecasts describe a typical weekday or weekend
  of short, old periods. They know nothing of holidays or events, and exist only
  for the 4 recorded car parks.
* **One run.** Each model was trained once (seed 42); no variance across seeds
  was measured. Speeds are for a laptop CPU (AMD Ryzen 3 3250U).
