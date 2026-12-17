# Phase 4 — Dataset analysis, preprocessing and leak-free splits

All figures below are computed by `python -m smartpark_ai.data.analyze` from the
manifests built by `build_manifests` and `prepare` (seed 42). No model has
been trained at this stage.

## 1. Sources

| Dataset | Origin | Licence | Used here |
|---|---|---|---|
| CNRPark+EXT (Amato et al., 2017) | cnrpark.it → official GitHub release | ODbL 1.0 | CNR-EXT 150×150 patches + official day splits; 4,521 full images kept for later |
| PKLot (de Almeida et al., 2015) | UFPR (official) | CC BY 4.0 | segmented patches + full images with XML space annotations |
| MetaPKLot | Hugging Face | "other" (not verified) | **not downloaded** — needs a decision (see §7) |

The CNRPark A/B subset (12,584 rows of the CSV) is *not* in the downloaded patch
archive, so only CNR-EXT (cameras 1–9) is used.

## 2. Integrity checks (whole archives)

| Check | CNR-EXT | PKLot |
|---|---:|---:|
| Patches indexed | 144,965 | 695,851 |
| Undecodable JPEG | 0 | 0 |
| Patch without an official label | 0 | 0 (label = folder) |
| Label listed but file missing | 0 | — |
| Label disagrees with the dataset CSV | 26 | — |
| Patch missing from the CSV | 0 | — |
| Files not matching the documented pattern | 0 | 3 (PklotInfo.pdf, licence, readme.txt) |
| Full images / XML annotations | — | 12,417 / 12,416 |
| XML without image / image without XML | — | 0 / 1 |

The 26 CNR-EXT patches whose two official label sources disagree (all:
label file "occupied", CSV "free"; visual inspection shows mostly empty or ambiguous
spaces) are **excluded** (26 rows) rather than guessed. One PKLot
full image (PUCPR 2012-11-06 18:48:46) has no XML and cannot be used for detection scoring.

Exact duplicate files (identical bytes): **194** files in 79 groups, of
which **79** carry contradictory labels: 78 PKLot PUCPR pairs (the same slot
and timestamp saved under both *Empty* and *Occupied*) and one pure-black CNR-EXT frame
(mean = std = 0) reused for 38 slots at dusk. All copies of these groups are **excluded**
(194 rows): no label can be trusted for them.

## 3. Composition

Patches kept after the exclusions of §2: **840,596** of 840,816 indexed (CNR-EXT 144,901, PKLot 695,695).

![class balance](fig_class_balance.png)

### Per camera / lot
| dataset | camera | patches | days | slots | % occupied |
|---|---|---:|---:|---:|---:|
| cnr_ext | camera1 | 15,713 | 23 | 35 | 59.2 |
| cnr_ext | camera2 | 4,095 | 23 | 9 | 64.5 |
| cnr_ext | camera3 | 9,469 | 23 | 21 | 56.7 |
| cnr_ext | camera4 | 16,573 | 23 | 37 | 56.4 |
| cnr_ext | camera5 | 20,832 | 23 | 46 | 54.0 |
| cnr_ext | camera6 | 20,103 | 23 | 44 | 52.9 |
| cnr_ext | camera7 | 21,106 | 23 | 46 | 49.8 |
| cnr_ext | camera8 | 24,071 | 23 | 54 | 53.4 |
| cnr_ext | camera9 | 12,939 | 23 | 28 | 56.9 |
| pklot | PUCPR | 424,067 | 38 | 100 | 45.8 |
| pklot | UFPR04 | 105,843 | 30 | 28 | 43.6 |
| pklot | UFPR05 | 165,785 | 33 | 40 | 58.8 |

### Per weather (PKLot "Cloudy" is mapped to "overcast")
| dataset | weather | patches | days | slots | % occupied |
|---|---|---:|---:|---:|---:|
| cnr_ext | overcast | 44,214 | 7 | 164 | 52.4 |
| cnr_ext | rainy | 37,522 | 6 | 164 | 49.6 |
| cnr_ext | sunny | 63,165 | 10 | 164 | 59.4 |
| pklot | overcast | 229,131 | 45 | 100 | 38.3 |
| pklot | rainy | 99,943 | 30 | 100 | 63.6 |
| pklot | sunny | 366,621 | 70 | 100 | 50.9 |

### Patch sizes
| dataset | w_min | w_median | w_max | h_min | h_median | h_max | kb_median |
|---|---:|---:|---:|---:|---:|---:|---:|
| cnr_ext | 126 | 150.0 | 150 | 137 | 150.0 | 150 | 2.7 |
| pklot | 26 | 42.0 | 93 | 36 | 63.0 | 176 | 1.8 |

![PKLot patch sizes](fig_pklot_patch_sizes.png)

Consequences for preprocessing: PKLot patches vary a lot in size and aspect, CNR-EXT
patches are fixed 150×150 → every patch is resized to a fixed square input; the class
balance differs per camera and weather → training subsets are rebalanced (test sets are not).

## 4. Preprocessing

`smartpark_ai/data/transforms.py` — decode → RGB → resize to N×N (N chosen in Phase 5,
default 128) → ImageNet mean/std. Training only: horizontal flip, rotation ±10°, random
crop 85–100 %, brightness/contrast ±25 % (lighting and weather changes between days).
Patches are stored once in two *pack* files (bytes + offsets in the manifest) and read on
demand, so RAM use does not grow with the dataset.

## 5. Leak-free splits

**Unit of splitting = (dataset, camera, day).** A camera shoots the same slots every few
minutes; a random per-image split would put near-identical twins in train and test.

* CNR-EXT: the authors' official days — train 15 / val 3 / test 5 days.
* PKLot: per lot and weather, days shuffled (seed 42) and cut 60 / 15 / 25 % —
  train 60 / val 15 / test 26 (lot, day) groups.
* Exact duplicates present in an earlier split are dropped from the later one
  (removed: val 0, test 0).

| Leakage check (must be 0) | Result |
|---|---:|
| (dataset, camera, day) groups in more than one split | 0 |
| calendar days in more than one split (same dataset) | 0 |
| identical images in more than one split | 0 |

Full splits:
| split | dataset | patches | % occupied |
|---|---|---:|---:|
| train | cnr_ext | 94,437 | 50.4 |
| train | pklot | 429,167 | 45.8 |
| val | cnr_ext | 18,645 | 71.9 |
| val | pklot | 103,890 | 68.0 |
| test | cnr_ext | 31,819 | 57.4 |
| test | pklot | 162,638 | 43.2 |

Known limit: inside each dataset the *same cameras* appear in train and test (different
days). Generalisation to an unseen car park is measured separately in Phase 5 by
cross-dataset tests (train on one dataset, test on the other).

## 6. Subsets for CPU training

| set | free | occupied | total |
|---|---:|---:|---:|
| train · CNR-EXT | 10,000 | 10,000 | 20,000 |
| train · PKLot | 10,000 | 10,000 | 20,000 |
| val · CNR-EXT | 2,000 | 2,000 | 4,000 |
| val · PKLot | 2,000 | 2,000 | 4,000 |
| test_cnr_ext · CNR-EXT | 13,547 | 18,272 | 31,819 |
| test_pklot · PKLot | 22,708 | 17,292 | 40,000 |

![subsets](fig_subsets.png)

* train / val: 50 % CNR-EXT / 50 % PKLot, 50 % free / 50 % occupied, spread over
  (camera, weather) in proportion to the available data.
* test: real class distribution — all CNR-EXT test days; a proportional sample of the
  PKLot test days.

## 7. PKLot full images (for detection in Phase 6)

| lot | images | days | spaces_median | unlabelled_spaces | missing_jpg |
|---|---:|---:|---:|---:|---:|
| PUCPR | 4,473 | 36 | 100.0 | 25,175 | 0 |
| UFPR04 | 3,791 | 30 | 28.0 | 303 | 0 |
| UFPR05 | 4,152 | 33 | 40.0 | 295 | 0 |

Spaces without an `occupied` attribute ("unlabelled") have no patch in PKLotSegmented;
PUCPR has many (25,175). Detection scoring in Phase 6 must ignore them
instead of counting them as free.

## 8. Open decisions

* **MetaPKLot** (Hugging Face, licence "other"): not downloaded. PKLot and CNR-EXT cover
  the patch-classification work; MetaPKLot would only matter if its re-annotations are
  needed. Requires reading its licence before any use.
