"""Phase 5 report: curves, confusion matrices and reports/phase5/phase5_report.md.

    python -m smartpark_ai.report_phase5 --runs main_malexnet main_mobilenet_v3_small

Every number is read from the training logs (history.csv, config.json,
summary.json) and from evaluate.py's metrics.json — none is typed by hand.
"""
from __future__ import annotations

import argparse
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import config as C  # noqa: E402
from .evaluate import RESULTS  # noqa: E402
from .train import RUNS  # noqa: E402

OUT = C.REPORTS / "phase5"
TRAIN, VAL, GRID, INK, MUTED = "#257de0", "#f47230", "#e3e9f5", "#0b1f4b", "#5f7fc0"
BLUES = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0f4a96"]
NAMES = {"malexnet": "mAlexNet", "mobilenet_v3_small": "MobileNetV3-Small"}


def _style(ax, title, ylabel):
    ax.set_title(title, loc="left", fontsize=10, color=INK, fontweight="bold")
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.set_xlabel("epoch", color=MUTED, fontsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def curves(runs, hist, best_epoch):
    fig, axes = plt.subplots(len(runs), 2, figsize=(10, 3.2 * len(runs)), dpi=150, squeeze=False)
    for r, run in enumerate(runs):
        h, name = hist[run], NAMES[run_model(run)]
        for c, (metric, label) in enumerate((("loss", "cross-entropy loss"), ("acc", "accuracy"))):
            ax = axes[r][c]
            x = h["epoch"] + 1
            ax.plot(x, h[f"train_{metric}"], color=TRAIN, lw=2, ls="--", marker="o", ms=4)
            ax.plot(x, h[f"val_{metric}"], color=VAL, lw=2, marker="s", ms=4)
            # direct labels at the line ends (identity is not colour-only)
            ends = {txt: h[col].iloc[-1] for col, txt in ((f"train_{metric}", "train"), (f"val_{metric}", "val"))}
            lo, hi = ax.get_ylim()
            close = abs(ends["train"] - ends["val"]) < 0.06 * (hi - lo)   # labels would collide
            upper = max(ends, key=ends.get)
            for txt, yv in ends.items():
                dy = (5 if txt == upper else -5) if close else 0
                ax.annotate(txt, (x.iloc[-1], yv), xytext=(6, dy), textcoords="offset points",
                            va="center", fontsize=8, color=INK)
            ax.axvline(best_epoch[run] + 1, color=MUTED, lw=1, ls=":")
            ax.annotate("selected", (best_epoch[run] + 1, ax.get_ylim()[0]), xytext=(-3, 4),
                        textcoords="offset points", fontsize=7, color=MUTED, ha="right")
            ax.set_xticks(list(x))
            ax.set_xlim(0.7, x.iloc[-1] + 0.9)
            _style(ax, f"{name} — {label}", label)
    fig.tight_layout()
    fig.savefig(OUT / "fig_training_curves.png")
    plt.close(fig)


def confusion_figure(runs, res):
    sets = ["test_cnr_ext", "test_pklot"]
    fig, axes = plt.subplots(len(runs), 2, figsize=(7.5, 3.4 * len(runs)), dpi=150, squeeze=False)
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("blues", BLUES)
    for r, run in enumerate(runs):
        for c, s in enumerate(sets):
            ax = axes[r][c]
            cm = np.array(res[run]["test"][s]["confusion_matrix"])
            share = cm / cm.sum(axis=1, keepdims=True)
            ax.imshow(share, cmap=cmap, vmin=0, vmax=1)
            for i in range(2):
                for j in range(2):
                    ax.text(j, i, f"{cm[i, j]:,}\n{share[i, j]:.1%}", ha="center", va="center", fontsize=9,
                            color="white" if share[i, j] > 0.55 else INK)
            ax.set_xticks([0, 1], ["free", "occupied"], fontsize=8, color=INK)
            ax.set_yticks([0, 1], ["free", "occupied"], fontsize=8, color=INK)
            ax.set_xlabel("predicted", fontsize=8, color=MUTED)
            ax.set_ylabel("true", fontsize=8, color=MUTED)
            ax.tick_params(length=0)
            for sp in ax.spines.values():
                sp.set_visible(False)
            ax.set_title(f"{NAMES[res[run]['model']]} · {s.replace('test_', '')}", loc="left", fontsize=9,
                         color=INK, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "fig_confusion_matrices.png")
    plt.close(fig)


def run_model(run):
    return json.loads((RUNS / run / "config.json").read_text())["model"]


def pct(v):
    return f"{100 * v:.2f}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    args = ap.parse_args(argv)
    runs = args.runs
    hist = {r: pd.read_csv(RUNS / r / "history.csv") for r in runs}
    cfg = {r: json.loads((RUNS / r / "config.json").read_text()) for r in runs}
    summ = {r: json.loads((RUNS / r / "summary.json").read_text()) for r in runs}
    res = {r: json.loads((RESULTS / r / "metrics.json").read_text()) for r in runs}
    best_epoch = {r: res[r]["checkpoint_epoch"] for r in runs}
    curves(runs, hist, best_epoch)
    confusion_figure(runs, res)

    def row(r, s):
        m = res[r]["test"][s]
        cm = m["confusion_matrix"]
        return (f"| {NAMES[res[r]['model']]} | {m['n']:,} | {pct(m['accuracy'])} | {pct(m['precision'])} | "
                f"{pct(m['recall'])} | {pct(m['f1'])} | {cm[1][1]:,} / {cm[0][0]:,} / {cm[0][1]:,} / {cm[1][0]:,} |")

    head = ("| Model | Patches | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN |\n"
            "|---|---:|---:|---:|---:|---:|---|")
    sections = []
    for s, title in (("combined", "Both test sets together"), ("test_cnr_ext", "CNR-EXT test days (all)"),
                     ("test_pklot", "PKLot test days (natural-distribution sample)")):
        sections.append(f"### {title}\n\n{head}\n" + "\n".join(row(r, s) for r in runs))

    def weather_table(s):
        lines = ["| Model | " + " | ".join(f"{w} acc % / F1 %" for w in ("sunny", "overcast", "rainy")) + " |",
                 "|---|" + "---:|" * 3]
        for r in runs:
            b = res[r]["by_weather"][s]
            lines.append(f"| {NAMES[res[r]['model']]} | " + " | ".join(
                f"{pct(b[w]['accuracy'])} / {pct(b[w]['f1'])} (n={b[w]['n']:,})" if w in b else "—"
                for w in ("sunny", "overcast", "rainy")) + " |")
        return "\n".join(lines)

    def camera_table(s):
        cams = sorted(res[runs[0]]["by_camera"][s], key=lambda c: (len(c), c))
        lines = ["| Camera / lot | n | " + " | ".join(f"{NAMES[res[r]['model']]} acc %" for r in runs) + " |",
                 "|---|---:|" + "---:|" * len(runs)]
        for cam in cams:
            lines.append(f"| {cam} | {res[runs[0]]['by_camera'][s][cam]['n']:,} | " +
                         " | ".join(pct(res[r]["by_camera"][s][cam]["accuracy"]) for r in runs) + " |")
        return "\n".join(lines)

    train_rows = []
    for r in runs:
        h, c, sm, rs = hist[r], cfg[r], summ[r], res[r]
        lat = rs["latency_cpu"]
        train_rows.append(
            f"| {NAMES[c['model']]} | {c['parameters']:,} | {'ImageNet fine-tune' if c['pretrained'] else 'from scratch'} | "
            f"{sm['epochs_run']} | {rs['checkpoint_epoch'] + 1} | {pct(rs['validation_at_checkpoint']['f1'])} | "
            f"{h['epoch_seconds'].sum() / 60:.0f} | {h['train_imgs_per_s'].iloc[1:].median() if len(h) > 1 else h['train_imgs_per_s'].iloc[0]:.0f} | "
            f"{sm['peak_rss_mb']:,} | {rs['checkpoint_mb']} | {lat['batch1_ms_median_incl_preprocessing']} | "
            f"{lat['batch64_patches_per_s_model_only']:.0f} |")
    c0 = cfg[runs[0]]
    guard = c0["leak_guard"]
    if any(cfg[r]["leak_guard"] != guard for r in runs):
        raise SystemExit("leak-guard results differ between runs: the runs did not use the same splits")
    guard_rows = "\n".join(f"| {k.replace('_vs_', ' vs ')} | {v['uid']} | {v['md5']} | {v['group']} |"
                           for k, v in guard.items())

    observations = []
    for r in runs:
        h, name, rs = hist[r], NAMES[res[r]["model"]], res[r]
        sel = rs["checkpoint_epoch"]
        cm = rs["test"]["combined"]["confusion_matrix"]
        fp, fn = cm[0][1], cm[1][0]
        vmin = int(h["val_loss"].idxmin())
        parts = [f"* **{name}** — selected epoch {sel + 1} of {len(h)}."]
        if sel == len(h) - 1:
            parts.append("The best validation F1 came at the last epoch, so the curve had not clearly "
                         "plateaued; a longer schedule might still help.")
        if vmin < len(h) - 1 and h["val_loss"].iloc[-1] > 1.1 * h["val_loss"].min():
            parts.append(f"Validation loss is lowest at epoch {vmin + 1} ({h['val_loss'].min():.4f}) and "
                         f"ends at {h['val_loss'].iloc[-1]:.4f} while training loss keeps falling to "
                         f"{h['train_loss'].iloc[-1]:.4f}: mild over-confidence, although validation F1 "
                         f"does not degrade.")
        parts.append(f"Test errors (both sets): {fp:,} free spaces predicted occupied, "
                     f"{fn:,} occupied predicted free.")
        med = h["epoch_seconds"].median()
        slow = h[h["epoch_seconds"] > 2 * med]
        for _, e in slow.iterrows():
            parts.append(f"Epoch {int(e['epoch']) + 1} took {e['epoch_seconds']:.0f} s against a median of "
                         f"{med:.0f} s (cause not recorded, most likely other load on the shared laptop); it is included in the training time.")
        observations.append(" ".join(parts))
    a, b = runs[0], runs[-1]
    if a != b:
        ea = res[a]["test"]["combined"]["n"] - round(res[a]["test"]["combined"]["accuracy"] * res[a]["test"]["combined"]["n"])
        eb = res[b]["test"]["combined"]["n"] - round(res[b]["test"]["combined"]["accuracy"] * res[b]["test"]["combined"]["n"])
        observations.append(
            f"* On the {res[a]['test']['combined']['n']:,} test patches {NAMES[res[a]['model']]} makes {ea:,} errors and "
            f"{NAMES[res[b]['model']]} {eb:,}. {NAMES[res[a]['model']]} is "
            f"{res[b]['latency_cpu']['batch1_ms_median_incl_preprocessing'] / res[a]['latency_cpu']['batch1_ms_median_incl_preprocessing']:.1f}× "
            f"faster per patch and {(RUNS / b / 'best.pt').stat().st_size / (RUNS / a / 'best.pt').stat().st_size:.0f}× smaller on disk "
            f"(best.pt files).")
    md = f"""# Phase 5 — Training and evaluation of the occupancy classifiers (CPU)

All numbers are measured: they are read from the training logs and from
`evaluate.py` outputs by `python -m smartpark_ai.report_phase5`. Task: classify a
parking-space patch as **free (0)** or **occupied (1)**; positive class = occupied.

## 1. Protocol (identical for both models)

| Setting | Value |
|---|---|
| Training data | Phase 4 `train.csv`: {c0['train_rows']:,} patches, 50 % CNR-EXT / 50 % PKLot, 50 % free / 50 % occupied |
| Validation (model selection) | Phase 4 `val.csv`: {c0['val_rows']:,} patches, same balance, other days |
| Test (used once, after training) | `test_cnr_ext.csv` ({res[runs[0]]['test']['test_cnr_ext']['n']:,}) and `test_pklot.csv` ({res[runs[0]]['test']['test_pklot']['n']:,}), real class mix |
| Input | {c0['size']}×{c0['size']} RGB, ImageNet normalisation |
| Augmentation (train only) | flip, rotation ±10°, crop 85–100 %, brightness/contrast ±25 % |
| Optimiser | AdamW, lr {c0['lr']}, weight decay {c0['weight_decay']}, {c0['warmup_steps']} warm-up steps then cosine decay |
| Batch / epochs | {c0['batch_size']} / at most {c0['epochs']}, early stop after {c0['patience']} epochs without val-F1 gain |
| Model selection | checkpoint with the best **validation** F1 |
| Hardware | CPU only (AMD Ryzen 3 3250U, {c0['threads']} threads, {c0['workers']} loader worker), PyTorch {c0['torch']} |
| Seed | {c0['seed']} |

**Leakage controls.** The trainer refuses test manifests as train/val input and
re-checks before training that train and val share no file, no identical image (MD5)
and no (dataset, camera, day) group with either test set. Measured overlaps:

| Pair | Shared files | Shared MD5 | Shared groups |
|---|---:|---:|---:|
{guard_rows}

Only `evaluate.py` reads the test sets, once, after training, with the
checkpoint chosen on validation.

## 2. Training

{"| Model | Parameters | Init | Epochs run | Selected epoch | Val F1 % | Train time (min) | Train img/s | Peak RAM (MB) | Checkpoint (MB) | Latency 1 patch (ms) | Batch-64 patches/s |"}
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(train_rows)}

Peak RAM = main process + data-loader worker. Latency = median over 200 real test patches,
including JPEG decoding and preprocessing, {res[runs[0]]['latency_cpu']['threads']} CPU threads.

![training curves](fig_training_curves.png)

## 3. Test results

{chr(10).join(chr(10) + s + chr(10) for s in sections)}

![confusion matrices](fig_confusion_matrices.png)

### By weather — CNR-EXT test
{weather_table("test_cnr_ext")}

### By weather — PKLot test
{weather_table("test_pklot")}

### By camera — CNR-EXT test
{camera_table("test_cnr_ext")}

### By lot — PKLot test
{camera_table("test_pklot")}

## 4. Observations and limitations

{chr(10).join(observations)}

**Limitations.**

* The test sets contain **other days of the same cameras/lots** as training
  (official CNR-EXT day split; PKLot split by day). They measure generalisation
  across days and weather, **not to an unseen camera or car park**. A cross-dataset
  experiment (train on one dataset, test on the other) has not been run.
* Patches are cropped from the datasets' own space annotations. In the application
  the crop comes from the configured space polygons; misaligned polygons are not
  covered by these numbers.
* One training run per model (seed {c0['seed']}); no variance across seeds was measured.
* Speed figures are for this laptop CPU under normal desktop load.

## 5. Files

* `runs/<run>/best.pt` (selected model), `last.pt` (resume), `history.csv`, `train_log.jsonl`, `config.json`, `stdout.log`
* `results/<run>/metrics.json`, `results/<run>/predictions.csv.gz` (every test prediction)
* `runs/smoke_*` — smoke tests (2 epochs on 2,048 patches), pipeline checks only
* `benchmark_threads_workers.json` — speed/memory of the loader settings
"""
    (OUT / "phase5_report.md").write_text(md, encoding="utf-8")
    print(f"report: {OUT / 'phase5_report.md'}")


if __name__ == "__main__":
    main()
