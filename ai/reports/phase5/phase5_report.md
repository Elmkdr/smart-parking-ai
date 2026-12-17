# Phase 5 — Training and evaluation of the occupancy classifiers (CPU)

All numbers are measured: they are read from the training logs and from
`evaluate.py` outputs by `python -m smartpark_ai.report_phase5`. Task: classify a
parking-space patch as **free (0)** or **occupied (1)**; positive class = occupied.

## 1. Protocol (identical for both models)

| Setting | Value |
|---|---|
| Training data | Phase 4 `train.csv`: 40,000 patches, 50 % CNR-EXT / 50 % PKLot, 50 % free / 50 % occupied |
| Validation (model selection) | Phase 4 `val.csv`: 8,000 patches, same balance, other days |
| Test (used once, after training) | `test_cnr_ext.csv` (31,819) and `test_pklot.csv` (40,000), real class mix |
| Input | 128×128 RGB, ImageNet normalisation |
| Augmentation (train only) | flip, rotation ±10°, crop 85–100 %, brightness/contrast ±25 % |
| Optimiser | AdamW, lr 0.001, weight decay 0.0001, 200 warm-up steps then cosine decay |
| Batch / epochs | 64 / at most 10, early stop after 3 epochs without val-F1 gain |
| Model selection | checkpoint with the best **validation** F1 |
| Hardware | CPU only (AMD Ryzen 3 3250U, 3 threads, 1 loader worker), PyTorch 2.15.0+cpu |
| Seed | 42 |

**Leakage controls.** The trainer refuses test manifests as train/val input and
re-checks before training that train and val share no file, no identical image (MD5)
and no (dataset, camera, day) group with either test set. Measured overlaps:

| Pair | Shared files | Shared MD5 | Shared groups |
|---|---:|---:|---:|
| train vs test_cnr_ext | 0 | 0 | 0 |
| val vs test_cnr_ext | 0 | 0 | 0 |
| train vs test_pklot | 0 | 0 | 0 |
| val vs test_pklot | 0 | 0 | 0 |

Only `evaluate.py` reads the test sets, once, after training, with the
checkpoint chosen on validation.

## 2. Training

| Model | Parameters | Init | Epochs run | Selected epoch | Val F1 % | Train time (min) | Train img/s | Peak RAM (MB) | Checkpoint (MB) | Latency 1 patch (ms) | Batch-64 patches/s |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mAlexNet | 25,180 | from scratch | 10 | 10 | 98.69 | 33 | 245 | 721 | 0.1 | 3.01 | 2212 |
| MobileNetV3-Small | 1,519,906 | ImageNet fine-tune | 10 | 9 | 99.66 | 118 | 71 | 703 | 5.91 | 12.32 | 400 |

Peak RAM = main process + data-loader worker. Latency = median over 200 real test patches,
including JPEG decoding and preprocessing, 3 CPU threads.

![training curves](fig_training_curves.png)

## 3. Test results


### Both test sets together

| Model | Patches | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN |
|---|---:|---:|---:|---:|---:|---|
| mAlexNet | 71,819 | 98.59 | 97.90 | 99.28 | 98.58 | 35,307 / 35,498 / 757 / 257 |
| MobileNetV3-Small | 71,819 | 99.84 | 99.80 | 99.87 | 99.83 | 35,518 / 36,183 / 72 / 46 |


### CNR-EXT test days (all)

| Model | Patches | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN |
|---|---:|---:|---:|---:|---:|---|
| mAlexNet | 31,819 | 98.41 | 98.50 | 98.74 | 98.62 | 18,041 / 13,273 / 274 / 231 |
| MobileNetV3-Small | 31,819 | 99.77 | 99.80 | 99.80 | 99.80 | 18,236 / 13,510 / 37 / 36 |


### PKLot test days (natural-distribution sample)

| Model | Patches | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN |
|---|---:|---:|---:|---:|---:|---|
| mAlexNet | 40,000 | 98.73 | 97.28 | 99.85 | 98.55 | 17,266 / 22,225 / 483 / 26 |
| MobileNetV3-Small | 40,000 | 99.89 | 99.80 | 99.94 | 99.87 | 17,282 / 22,673 / 35 / 10 |


![confusion matrices](fig_confusion_matrices.png)

### By weather — CNR-EXT test
| Model | sunny acc % / F1 % | overcast acc % / F1 % | rainy acc % / F1 % |
|---|---:|---:|---:|
| mAlexNet | 98.17 / 97.67 (n=12,600) | 99.43 / 99.61 (n=6,365) | 98.15 / 98.63 (n=12,854) |
| MobileNetV3-Small | 99.83 / 99.77 (n=12,600) | 99.87 / 99.91 (n=6,365) | 99.67 / 99.75 (n=12,854) |

### By weather — PKLot test
| Model | sunny acc % / F1 % | overcast acc % / F1 % | rainy acc % / F1 % |
|---|---:|---:|---:|
| mAlexNet | 98.33 / 98.01 (n=25,320) | 99.82 / 99.79 (n=10,335) | 98.48 / 98.54 (n=4,345) |
| MobileNetV3-Small | 99.84 / 99.80 (n=25,320) | 99.97 / 99.97 (n=10,335) | 99.98 / 99.98 (n=4,345) |

### By camera — CNR-EXT test
| Camera / lot | n | mAlexNet acc % | MobileNetV3-Small acc % |
|---|---:|---:|---:|
| camera1 | 3,430 | 97.38 | 99.45 |
| camera2 | 891 | 98.65 | 99.78 |
| camera3 | 2,100 | 97.48 | 99.86 |
| camera4 | 3,699 | 99.13 | 99.89 |
| camera5 | 4,599 | 99.46 | 99.93 |
| camera6 | 4,356 | 98.90 | 99.84 |
| camera7 | 4,600 | 97.52 | 99.74 |
| camera8 | 5,292 | 98.94 | 99.70 |
| camera9 | 2,852 | 97.37 | 99.75 |

### By lot — PKLot test
| Camera / lot | n | mAlexNet acc % | MobileNetV3-Small acc % |
|---|---:|---:|---:|
| PUCPR | 23,506 | 99.53 | 99.97 |
| UFPR04 | 5,749 | 98.07 | 100.00 |
| UFPR05 | 10,745 | 97.32 | 99.66 |

## 4. Observations and limitations

* **mAlexNet** — selected epoch 10 of 10. The best validation F1 came at the last epoch, so the curve had not clearly plateaued; a longer schedule might still help. Test errors (both sets): 757 free spaces predicted occupied, 257 occupied predicted free.
* **MobileNetV3-Small** — selected epoch 9 of 10. Validation loss is lowest at epoch 4 (0.0181) and ends at 0.0233 while training loss keeps falling to 0.0017: mild over-confidence, although validation F1 does not degrade. Test errors (both sets): 72 free spaces predicted occupied, 46 occupied predicted free. Epoch 3 took 1719 s against a median of 593 s (cause not recorded, most likely other load on the shared laptop); it is included in the training time.
* On the 71,819 test patches mAlexNet makes 1,014 errors and MobileNetV3-Small 118. mAlexNet is 4.1× faster per patch and 59× smaller on disk (best.pt files).

**Limitations.**

* The test sets contain **other days of the same cameras/lots** as training
  (official CNR-EXT day split; PKLot split by day). They measure generalisation
  across days and weather, **not to an unseen camera or car park**. A cross-dataset
  experiment (train on one dataset, test on the other) has not been run.
* Patches are cropped from the datasets' own space annotations. In the application
  the crop comes from the configured space polygons; misaligned polygons are not
  covered by these numbers.
* One training run per model (seed 42); no variance across seeds was measured.
* Speed figures are for this laptop CPU under normal desktop load.

## 5. Files

* `runs/<run>/best.pt` (selected model), `last.pt` (resume), `history.csv`, `train_log.jsonl`, `config.json`, `stdout.log`
* `results/<run>/metrics.json`, `results/<run>/predictions.csv.gz` (every test prediction)
* `runs/smoke_*` — smoke tests (2 epochs on 2,048 patches), pipeline checks only
* `benchmark_threads_workers.json` — speed/memory of the loader settings
