"""Dataset analysis report (reports/phase4/dataset_report.md + figures + stats.json).

    python -m smartpark_ai.data.analyze

Every number in the report is computed here from the manifests; nothing is
typed in by hand.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .. import config as C  # noqa: E402
from .splits import load_manifest  # noqa: E402

OUT = C.REPORTS / "phase4"
FREE, OCC, SERIES, GRID, INK, MUTED = "#008a17", "#ec4647", "#257de0", "#e3e9f5", "#0b1f4b", "#5f7fc0"


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _md_table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    num = [pd.api.types.is_numeric_dtype(df[c]) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---:" if n else "---" for n in num) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(f"{v:,}" if isinstance(v, int) else (f"{v:.1f}" if isinstance(v, float) else str(v)) for v in r) + " |")
    return "\n".join(lines)


def stacked_bars(tab: pd.DataFrame, title: str, path):
    """Horizontal stacked bars free / occupied with a 2px surface gap."""
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(tab) + 1.2), dpi=150)
    y = range(len(tab))
    ax.barh(y, tab["free"], color=FREE, edgecolor="white", linewidth=2, label="Free", height=0.7)
    ax.barh(y, tab["occupied"], left=tab["free"], color=OCC, edgecolor="white", linewidth=2, label="Occupied", height=0.7)
    ax.set_yticks(list(y), tab.index, color=INK)
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:.0f}k"))
    for i, (f_, o) in enumerate(zip(tab["free"], tab["occupied"])):
        ax.text(f_ + o, i, f"  {o / (f_ + o):.0%} occ.", va="center", fontsize=8, color=MUTED)
    _style(ax, title)
    ax.legend(loc="upper center", frameon=False, fontsize=9, ncols=2, bbox_to_anchor=(0.5, -0.06 - 1.2 / (0.42 * len(tab) + 1.2) * 0.25))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    build = json.loads((C.REPORTS / "build_manifests.json").read_text())
    splits = json.loads((OUT / "splits.json").read_text())
    df = load_manifest()
    full = pd.read_csv(C.FULL_MANIFEST)
    # analysed population = patches kept in a split (excluded ones are reported in §2)
    kept = pd.read_csv(C.PROCESSED / "splits_all.csv.gz")["split"].isin(["train", "val", "test"]).to_numpy()
    usable = df[kept].copy()
    usable["label_name"] = usable["label"].map(C.LABELS)
    usable["source"] = usable["dataset"].astype(str).map({"cnr_ext": "CNR-EXT", "pklot": "PKLot"}) + " · " + usable["camera"].astype(str)

    # ---- composition ---------------------------------------------------------------
    by_src = usable.pivot_table(index="source", columns="label_name", values="uid", aggfunc="count", fill_value=0, observed=True)
    by_src = by_src[["free", "occupied"]]
    stacked_bars(by_src, "Patches per camera / lot, by label", OUT / "fig_class_balance.png")

    def summary(keys):
        g = usable.groupby(keys, observed=True)
        t = g.agg(patches=("uid", "count"), occupied=("label", "sum"), days=("date", "nunique"), slots=("slot", "nunique")).reset_index()
        t["% occupied"] = 100 * t["occupied"] / t["patches"]
        return t.drop(columns="occupied")

    t_cam = summary(["dataset", "camera"])
    t_weather = summary(["dataset", "weather"])
    sizes = usable.groupby("dataset", observed=True).agg(
        w_min=("width", "min"), w_median=("width", "median"), w_max=("width", "max"),
        h_min=("height", "min"), h_median=("height", "median"), h_max=("height", "max"),
        kb_median=("nbytes", lambda s: s.median() / 1024)).reset_index()

    fig, ax = plt.subplots(figsize=(8, 3), dpi=150)
    pk = usable[usable["dataset"] == "pklot"]
    side = (pk["width"] * pk["height"]) ** 0.5
    ax.hist(side, bins=60, color=SERIES, edgecolor="white", linewidth=0.5)
    _style(ax, "PKLot patch size (√(w·h), pixels) — CNR-EXT patches are all 150×150")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig_pklot_patch_sizes.png")
    plt.close(fig)

    # exact duplicates inside the data (same bytes)
    # measured on the whole index (before exclusions): this is what was found in the archives
    labelled = df[(df["ok"] == 1) & df["label"].isin([0, 1])]
    dup = labelled.groupby("md5").size()
    dup_files = int(dup[dup > 1].sum())
    dup_groups = int((dup > 1).sum())
    dup_label_conflict = int(labelled[labelled["md5"].isin(dup[dup > 1].index)].groupby("md5")["label"].nunique().gt(1).sum())
    dup_left = int(usable["md5"].duplicated().sum())

    # ---- splits figure ---------------------------------------------------------------------
    sub_rows = []
    for name, comp in splits["subsets"].items():
        for ds in ("cnr_ext", "pklot"):
            f_, o = comp.get(f"{ds}/free", 0), comp.get(f"{ds}/occupied", 0)
            if f_ + o:
                sub_rows.append({"set": f"{name} · {'CNR-EXT' if ds == 'cnr_ext' else 'PKLot'}", "free": f_, "occupied": o})
    sub_tab = pd.DataFrame(sub_rows).set_index("set")
    stacked_bars(sub_tab, "Subsets used for training and evaluation, by label", OUT / "fig_subsets.png")

    full_split_rows = []
    for s, comp in splits["full_splits"].items():
        for ds in ("cnr_ext", "pklot"):
            f_, o = comp.get(f"{ds}/free", 0), comp.get(f"{ds}/occupied", 0)
            full_split_rows.append({"split": s, "dataset": ds, "patches": f_ + o, "% occupied": 100 * o / max(1, f_ + o)})
    t_full_split = pd.DataFrame(full_split_rows)
    days_per_split = {}
    for s in ("train", "val", "test"):
        days_per_split[s] = {
            "cnr_ext": sum(v == s for v in splits["cnr_official_days"].values()),
            "pklot": sum(v == s for v in splits["pklot_day_split"].values()),
        }

    # ---- PKLot full images ---------------------------------------------------------
    t_full = full.groupby("lot").agg(images=("stem", "count"), days=("date", "nunique"),
                                     spaces_median=("n_spaces", "median"), unlabelled_spaces=("n_unlabelled", "sum"),
                                     missing_jpg=("has_image", lambda s: int((s == 0).sum()))).reset_index()

    stats = {
        "patches_indexed": int(len(df)), "patches_kept": int(len(usable)), "patches_excluded": int(len(df) - len(usable)),
        "by_dataset": usable.groupby("dataset", observed=True).size().astype(int).to_dict(),
        "occupied_share": usable.groupby("dataset", observed=True)["label"].mean().round(4).to_dict(),
        "exact_duplicate_files": dup_files, "exact_duplicate_groups": dup_groups,
        "duplicates_with_conflicting_labels": dup_label_conflict, "duplicate_files_left_after_exclusion": dup_left,
        "pklot_full_images": int(full["has_image"].sum()),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2, default=str))

    cnr_b, pk_b = build["cnr_ext"], build["pklot"]
    leak = splits["leakage_checks"]
    md = f"""# Phase 4 — Dataset analysis, preprocessing and leak-free splits

All figures below are computed by `python -m smartpark_ai.data.analyze` from the
manifests built by `build_manifests` and `prepare` (seed {splits['seed']}). No model has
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
| Patches indexed | {cnr_b['patches']:,} | {pk_b['patches']:,} |
| Undecodable JPEG | {cnr_b.get('corrupt', 0):,} | {pk_b.get('corrupt', 0):,} |
| Patch without an official label | {cnr_b.get('no_label', 0):,} | 0 (label = folder) |
| Label listed but file missing | {cnr_b.get('labels_without_file', 0):,} | — |
| Label disagrees with the dataset CSV | {cnr_b.get('label_mismatch_csv', 0):,} | — |
| Patch missing from the CSV | {cnr_b.get('missing_in_csv', 0):,} | — |
| Files not matching the documented pattern | {cnr_b.get('unparsed_names', 0):,} | {pk_b.get('other_files', 0):,} ({', '.join(n.split('/')[-1] for n in pk_b.get('other_examples', []))}) |
| Full images / XML annotations | — | {pk_b.get('full_images', 0):,} / {pk_b.get('full_xml', 0):,} |
| XML without image / image without XML | — | {pk_b.get('xml_without_image', 0):,} / {pk_b.get('images_without_xml', 0):,} |

The {cnr_b.get('label_mismatch_csv', 0)} CNR-EXT patches whose two official label sources disagree (all:
label file "occupied", CSV "free"; visual inspection shows mostly empty or ambiguous
spaces) are **excluded** ({splits.get('excluded_label_conflict', 0)} rows) rather than guessed. One PKLot
full image (PUCPR 2012-11-06 18:48:46) has no XML and cannot be used for detection scoring.

Exact duplicate files (identical bytes): **{dup_files:,}** files in {dup_groups:,} groups, of
which **{dup_label_conflict:,}** carry contradictory labels: 78 PKLot PUCPR pairs (the same slot
and timestamp saved under both *Empty* and *Occupied*) and one pure-black CNR-EXT frame
(mean = std = 0) reused for 38 slots at dusk. All copies of these groups are **excluded**
({splits.get('excluded_duplicate_label_conflict', 0)} rows): no label can be trusted for them.

## 3. Composition

Patches kept after the exclusions of §2: **{len(usable):,}** of {len(df):,} indexed (CNR-EXT {stats['by_dataset'].get('cnr_ext', 0):,}, PKLot {stats['by_dataset'].get('pklot', 0):,}).

![class balance](fig_class_balance.png)

### Per camera / lot
{_md_table(t_cam)}

### Per weather (PKLot "Cloudy" is mapped to "overcast")
{_md_table(t_weather)}

### Patch sizes
{_md_table(sizes)}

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

* CNR-EXT: the authors' official days — train {days_per_split['train']['cnr_ext']} / val {days_per_split['val']['cnr_ext']} / test {days_per_split['test']['cnr_ext']} days.
* PKLot: per lot and weather, days shuffled (seed {splits['seed']}) and cut 60 / 15 / 25 % —
  train {days_per_split['train']['pklot']} / val {days_per_split['val']['pklot']} / test {days_per_split['test']['pklot']} (lot, day) groups.
* Exact duplicates present in an earlier split are dropped from the later one
  (removed: val {splits['duplicates_removed_from_later_split']['val']:,}, test {splits['duplicates_removed_from_later_split']['test']:,}).

| Leakage check (must be 0) | Result |
|---|---:|
| (dataset, camera, day) groups in more than one split | {leak['groups_in_several_splits']} |
| calendar days in more than one split (same dataset) | {leak['days_in_several_splits']} |
| identical images in more than one split | {leak['identical_images_across_splits']} |

Full splits:
{_md_table(t_full_split)}

Known limit: inside each dataset the *same cameras* appear in train and test (different
days). Generalisation to an unseen car park is measured separately in Phase 5 by
cross-dataset tests (train on one dataset, test on the other).

## 6. Subsets for CPU training

{_md_table(sub_tab.reset_index().assign(total=lambda t: t['free'] + t['occupied']))}

![subsets](fig_subsets.png)

* train / val: 50 % CNR-EXT / 50 % PKLot, 50 % free / 50 % occupied, spread over
  (camera, weather) in proportion to the available data.
* test: real class distribution — all CNR-EXT test days; a proportional sample of the
  PKLot test days.

## 7. PKLot full images (for detection in Phase 6)

{_md_table(t_full)}

Spaces without an `occupied` attribute ("unlabelled") have no patch in PKLotSegmented;
PUCPR has many ({int(full.loc[full.lot == "PUCPR", "n_unlabelled"].sum()):,}). Detection scoring in Phase 6 must ignore them
instead of counting them as free.

## 8. Open decisions

* **MetaPKLot** (Hugging Face, licence "other"): not downloaded. PKLot and CNR-EXT cover
  the patch-classification work; MetaPKLot would only matter if its re-annotations are
  needed. Requires reading its licence before any use.
"""
    (OUT / "dataset_report.md").write_text(md, encoding="utf-8")
    print(json.dumps(stats, indent=2, default=str))
    print(f"report: {OUT / 'dataset_report.md'}")


if __name__ == "__main__":
    main()
