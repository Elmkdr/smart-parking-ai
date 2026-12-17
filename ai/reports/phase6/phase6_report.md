# Phase 6 — Detection service: end-to-end evaluation on whole camera images

All numbers are measured by `python -m smartpark_ai.evaluate_detection` and read
from its outputs by `python -m smartpark_ai.report_phase6`.

## 1. What is evaluated

The AI service receives a whole camera image and the outline of every parking
space, and answers *occupied* or *free* per space. This is evaluated on whole
PKLot images (three cameras: UFPR04, UFPR05, PUCPR) against the official XML labels.

* **Method 1 — trained classifier.** Each space is cut out of the image and
  classified by the MobileNetV3-Small trained in Phase 5 (threshold 0.5, as trained).
  The cut follows the rule the PKLot authors used for their patches, found by
  comparing candidate crops with the official patches: rotated rectangle turned
  upright, then a further 90° if wider than tall. `tests/test_inference.py`
  re-checks on real images that the crops have exactly the official patch size
  and a median pixel correlation above 0.99 with the official patches.
* **Method 2 — pretrained YOLO (not trained by us).** COCO-pretrained YOLO11
  detects cars, motorcycles, buses and trucks; a space is occupied when one
  vehicle box covers at least a minimum share of its area.

**Protocol.** Images come from the Phase 4 day split. The YOLO settings (weights,
input size, confidence, minimum coverage) were chosen on **117 validation-day
images only**; then both methods were run **once** on the same **450 test-day images**
(26 lot-days), equally spread over weather. 127 spaces
without an official label (PUCPR) are ignored — never counted as free.

## 2. Results on test days

| Scope | Method | Images | Spaces | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN | Count MAE | Exact count % |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
| overall | MobileNetV3-Small (trained by us) | 450 | 25,073 | 99.90 | 99.91 | 99.89 | 99.90 | 12,620 / 12,428 / 11 / 14 | 0.06 | 95.56 |
| overall | YOLO11 pretrained (COCO) | 450 | 25,073 | 90.76 | 99.70 | 81.91 | 89.93 | 10,348 / 12,408 / 31 / 2,286 | 5.14 | 57.78 |
| UFPR04 | MobileNetV3-Small (trained by us) | 150 | 4,195 | 99.95 | 99.93 | 99.93 | 99.93 | 1,395 / 2,798 / 1 / 1 | 0.01 | 98.67 |
| UFPR04 | YOLO11 pretrained (COCO) | 150 | 4,195 | 99.67 | 99.57 | 99.43 | 99.50 | 1,388 / 2,793 / 6 / 8 | 0.09 | 92.67 |
| UFPR05 | MobileNetV3-Small (trained by us) | 150 | 5,979 | 99.73 | 99.80 | 99.84 | 99.82 | 4,421 / 1,542 / 9 / 7 | 0.11 | 92.00 |
| UFPR05 | YOLO11 pretrained (COCO) | 150 | 5,979 | 97.24 | 100.00 | 96.27 | 98.10 | 4,263 / 1,551 / 0 / 165 | 1.10 | 43.33 |
| PUCPR | MobileNetV3-Small (trained by us) | 150 | 14,899 | 99.95 | 99.99 | 99.91 | 99.95 | 6,804 / 8,088 / 1 / 6 | 0.05 | 96.00 |
| PUCPR | YOLO11 pretrained (COCO) | 150 | 14,899 | 85.65 | 99.47 | 68.97 | 81.46 | 4,697 / 8,064 / 25 / 2,113 | 14.21 | 37.33 |

*Count MAE* = mean absolute difference between the predicted and the true number of
occupied spaces per image; *Exact count* = share of images where that number is exactly right.

![methods by lot](fig_methods_by_lot.png)

### By weather

| Scope | Method | Images | Spaces | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN | Count MAE | Exact count % |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
| overcast | MobileNetV3-Small (trained by us) | 150 | 8,397 | 99.95 | 99.98 | 99.93 | 99.95 | 4,379 / 4,014 / 1 / 3 | 0.03 | 97.33 |
| overcast | YOLO11 pretrained (COCO) | 150 | 8,397 | 93.14 | 99.92 | 86.92 | 92.97 | 3,809 / 4,012 / 3 / 573 | 3.84 | 62.67 |
| rainy | MobileNetV3-Small (trained by us) | 150 | 8,387 | 99.93 | 99.98 | 99.90 | 99.94 | 4,808 / 3,573 / 1 / 5 | 0.04 | 96.67 |
| rainy | YOLO11 pretrained (COCO) | 150 | 8,387 | 89.13 | 99.90 | 81.13 | 89.54 | 3,905 / 3,570 / 4 / 908 | 6.04 | 49.33 |
| sunny | MobileNetV3-Small (trained by us) | 150 | 8,289 | 99.82 | 99.74 | 99.83 | 99.78 | 3,433 / 4,841 / 9 / 6 | 0.10 | 92.67 |
| sunny | YOLO11 pretrained (COCO) | 150 | 8,289 | 90.00 | 99.10 | 76.59 | 86.40 | 2,634 / 4,826 / 24 / 805 | 5.53 | 61.33 |

### Speed (CPU, AMD Ryzen 3 3250U, per whole image, excluding drawing)

| Method | Median ms | 95th percentile ms |
|---|---:|---:|
| MobileNetV3-Small (trained by us) | 214 | 634 |
| YOLO11 pretrained (COCO) | 1460 | 2291 |

## 3. YOLO configuration chosen on validation days

Selected: **yolo11s.pt at 1280 px, confidence ≥ 0.05, coverage ≥ 0.4**
(validation F1 90.98 %). Best five of 168 configurations:

| Weights | Input px | Confidence | Coverage | Val F1 % | Median ms |
|---|---:|---:|---:|---:|---:|
| yolo11s.pt | 1280 | 0.05 | 0.4 | 90.98 | 1346 |
| yolo11s.pt | 1280 | 0.05 | 0.3 | 90.92 | 1346 |
| yolo11s.pt | 1280 | 0.05 | 0.2 | 90.68 | 1346 |
| yolo11n.pt | 1280 | 0.05 | 0.3 | 90.52 | 521 |
| yolo11n.pt | 1280 | 0.05 | 0.4 | 90.23 | 521 |

![yolo validation](fig_yolo_validation.png)

## 4. Limitations

* Only PKLot whole images are evaluated end to end: the CNR-EXT per-camera space
  coordinates are not part of the downloaded archives, and the official site
  could not be reached to verify them (TLS certificate error).
* The test images come from the same three cameras as training (other days).
  They do not measure a new camera or car park.
* UFPR04's camera was moved twice during the dataset. The evaluation uses each
  image's own official outlines; the app uses one fixed layout per camera, so the
  UFPR04 sample images are restricted to the matching camera position.
* YOLO is used as published (COCO); it was not fine-tuned on parking data, by
  design (CPU-only machine). Its errors are almost all missed vehicles (recall
  81.91 % against precision
  99.70 %); the weakest camera is
  PUCPR (recall 68.97 %), where cars are small and partly hidden.
* The chosen YOLO confidence is at the edge of the values tried, so a setting outside the grid might score slightly better on validation; it was not explored further.
* Uploaded images must be taken from the camera's viewpoint: the outlines are fixed.

## 5. Files

* `detection_metrics.json` — every number above; `test_predictions.csv.gz` — one row per space, image and method
* `yolo_validation_grid.csv` — every YOLO configuration tried on validation days
* `example_<lot>_<weather>_<method>.jpg` — annotated test images
* `../../models/yolo_config.json`, `../../models/detection_metrics_summary.json` — read by the AI service
