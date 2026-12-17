"""Phase 6 report + the two small files the AI service reads.

    python -m smartpark_ai.report_phase6

Reads reports/phase6/detection_metrics.json and yolo_validation_grid.csv
(written by evaluate_detection.py) and writes:
* reports/phase6/phase6_report.md, fig_methods_by_lot.png, fig_yolo_validation.png
* models/yolo_config.json — the YOLO settings chosen on validation days
* models/detection_metrics_summary.json — the measured whole-image results shown in the admin UI
Every number comes from those files; none is typed by hand.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import config as C  # noqa: E402
from .evaluate_detection import LOTS, OUT  # noqa: E402

MODELS = C.AI_ROOT / "models"
# same validated two-series palette as Phase 5: blue = trained classifier, orange = YOLO
CLF, YOLO, GRID, INK, MUTED = "#257de0", "#f47230", "#e3e9f5", "#0b1f4b", "#5f7fc0"
LABEL = {"classifier": "MobileNetV3-Small (trained by us)", "yolo": "YOLO11 pretrained (COCO)"}
COLOR = {"classifier": CLF, "yolo": YOLO}


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=10, color=INK, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8, length=0)
    ax.set_axisbelow(True)


def fig_methods(m):
    groups = ["overall", *LOTS]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.4), dpi=150)
    y = range(len(groups))
    for k, method in enumerate(("classifier", "yolo")):
        d = m["methods"][method]
        vals = [d["overall"] if g == "overall" else d["by_lot"][g] for g in groups]
        off = -0.17 if k == 0 else 0.17
        f1 = [100 * v["spaces"]["f1"] for v in vals]
        a1.scatter(f1, [i + off for i in y], color=COLOR[method], s=46, zorder=3,
                   marker="o" if k == 0 else "s", edgecolors="white", linewidths=1.5, label=LABEL[method])
        for i, v in zip(y, f1):
            a1.annotate(f"{v:.1f}", (v, i + off), xytext=(7, 0), textcoords="offset points", va="center",
                        fontsize=7.5, color=INK)
        mae = [v["count_mae"] for v in vals]
        a2.barh([i + off for i in y], mae, height=0.32, color=COLOR[method], label=LABEL[method])
        for i, v in zip(y, mae):
            a2.annotate(f"{v:.2f}", (v, i + off), xytext=(4, 0), textcoords="offset points", va="center",
                        fontsize=7.5, color=INK)
    for ax in (a1, a2):
        ax.set_yticks(list(y), groups, color=INK, fontsize=8.5)
        ax.invert_yaxis()
    lo = min(100 * m["methods"][k]["by_lot"][g]["spaces"]["f1"] for k in m["methods"] for g in LOTS)
    a1.set_xlim(max(0, lo - 6), 101.5)
    a1.grid(axis="x", color=GRID, linewidth=0.8)
    a1.set_xlabel("space-level F1 (%) — axis does not start at 0", color=MUTED, fontsize=8)
    _style(a1, "F1 per space, PKLot test days")
    a2.grid(axis="x", color=GRID, linewidth=0.8)
    a2.set_xlim(0, max(m["methods"][k]["by_lot"][g]["count_mae"] for k in m["methods"] for g in LOTS) * 1.25)
    a2.set_xlabel("mean absolute error of the occupied count per image (spaces)", color=MUTED, fontsize=8)
    _style(a2, "Count error per image (lower is better)")
    h, lab = a1.get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=2, frameon=False, fontsize=8.5, labelcolor=INK)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(OUT / "fig_methods_by_lot.png")
    plt.close(fig)


def fig_validation(grid, best):
    g = grid[(grid.weights == best["weights"]) & (grid.imgsz == best["imgsz"])]
    fig, ax = plt.subplots(figsize=(6.5, 3.2), dpi=150)
    confs = sorted(g.conf.unique())
    blues = ["#0f4a96", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7"]  # dark = low confidence
    for i, c in enumerate(confs):
        s = g[g.conf == c].sort_values("min_coverage")
        col = blues[min(i, len(blues) - 1)]
        ax.plot(s.min_coverage, 100 * s.f1, color=col, lw=2, marker="o", ms=4)
        ax.annotate(f"conf {c:g}", (s.min_coverage.iloc[-1], 100 * s.f1.iloc[-1]), xytext=(5, 0),
                    textcoords="offset points", va="center", fontsize=7.5, color=INK)
    ax.scatter([best["min_coverage"]], [100 * best["f1"]], s=110, facecolors="none", edgecolors=INK, lw=1.5, zorder=4)
    ax.annotate("chosen", (best["min_coverage"], 100 * best["f1"]), xytext=(0, -14), textcoords="offset points",
                ha="center", fontsize=7.5, color=INK)
    ax.set_xlabel("minimum share of the space covered by a vehicle box", color=MUTED, fontsize=8)
    ax.set_ylabel("validation F1 (%)", color=MUTED, fontsize=8)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_xlim(g.min_coverage.min() - 0.03, g.min_coverage.max() + 0.12)
    _style(ax, f"YOLO tuning on validation days — {best['weights']} @ {int(best['imgsz'])} px")
    fig.tight_layout()
    fig.savefig(OUT / "fig_yolo_validation.png")
    plt.close(fig)


def pct(v):
    return f"{100 * v:.2f}"


def main():
    m = json.loads((OUT / "detection_metrics.json").read_text())
    grid = pd.read_csv(OUT / "yolo_validation_grid.csv")
    best = m["yolo_selected_on_validation"]
    fig_methods(m)
    fig_validation(grid, best)

    # files read by the AI service
    (MODELS / "yolo_config.json").write_text(json.dumps({
        "weights": best["weights"], "imgsz": int(best["imgsz"]), "conf": float(best["conf"]),
        "min_coverage": float(best["min_coverage"]),
        "selected_on": f"PKLot validation days ({m['protocol']['val_images']} images), best space-level F1"}, indent=2))
    summary = {"test_images": m["protocol"]["test_images"], "lots": list(LOTS), "dataset": "PKLot test days"}
    for k, v in m["methods"].items():
        o = v["overall"]
        summary[k] = {**{x: o["spaces"][x] for x in ("accuracy", "precision", "recall", "f1")},
                      "count_mae": o["count_mae"], "images_exact_count": o["images_exact_count"],
                      "median_ms_per_image": v["median_ms_per_image"]}
    (MODELS / "detection_metrics_summary.json").write_text(json.dumps(summary, indent=2))

    def row(method, d, name):
        s, cm = d["spaces"], d["spaces"]["confusion_matrix"]
        return (f"| {name} | {LABEL[method]} | {d['images']} | {sum(map(sum, cm)):,} | {pct(s['accuracy'])} | "
                f"{pct(s['precision'])} | {pct(s['recall'])} | {pct(s['f1'])} | {cm[1][1]:,} / {cm[0][0]:,} / "
                f"{cm[0][1]:,} / {cm[1][0]:,} | {d['count_mae']:.2f} | {pct(d['images_exact_count'])} |")

    head = ("| Scope | Method | Images | Spaces | Accuracy % | Precision % | Recall % | F1 % | TP / TN / FP / FN "
            "| Count MAE | Exact count % |\n|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|")
    rows = []
    for scope in ("overall", *LOTS):
        for method in ("classifier", "yolo"):
            d = m["methods"][method]
            rows.append(row(method, d["overall"] if scope == "overall" else d["by_lot"][scope], scope))
    weather = []
    for w in m["methods"]["classifier"]["by_weather"]:
        for method in ("classifier", "yolo"):
            weather.append(row(method, m["methods"][method]["by_weather"][w], w))
    speed = "\n".join(f"| {LABEL[k]} | {v['median_ms_per_image']:.0f} | {v['p95_ms_per_image']:.0f} |"
                      for k, v in m["methods"].items())
    top = grid.sort_values("f1", ascending=False).head(5)
    top_rows = "\n".join(f"| {r.weights} | {r.imgsz} | {r.conf:g} | {r.min_coverage:g} | {pct(r.f1)} | {r.median_ms:.0f} |"
                         for r in top.itertuples())
    p = m["protocol"]
    worst_lot = min(LOTS, key=lambda g: m["methods"]["yolo"]["by_lot"][g]["spaces"]["recall"])
    edges = [k for k in ("conf", "min_coverage") if best[k] in (grid[k].min(), grid[k].max())]
    edge_note = ("\n* The chosen YOLO " + " and ".join({"conf": "confidence", "min_coverage": "coverage"}[k] for k in edges)
                 + " is at the edge of the values tried, so a setting outside the grid might score slightly"
                 " better on validation; it was not explored further.") if edges else ""
    md = f"""# Phase 6 — Detection service: end-to-end evaluation on whole camera images

All numbers are measured by `python -m smartpark_ai.evaluate_detection` and read
from its outputs by `python -m smartpark_ai.report_phase6`.

## 1. What is evaluated

The AI service receives a whole camera image and the outline of every parking
space, and answers *occupied* or *free* per space. This is evaluated on whole
PKLot images (three cameras: {", ".join(LOTS)}) against the official XML labels.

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
input size, confidence, minimum coverage) were chosen on **{p['val_images']} validation-day
images only**; then both methods were run **once** on the same **{p['test_images']} test-day images**
({len(p['test_days'])} lot-days), equally spread over weather. {p['unlabelled_spaces_ignored']:,} spaces
without an official label (PUCPR) are ignored — never counted as free.

## 2. Results on test days

{head}
{chr(10).join(rows)}

*Count MAE* = mean absolute difference between the predicted and the true number of
occupied spaces per image; *Exact count* = share of images where that number is exactly right.

![methods by lot](fig_methods_by_lot.png)

### By weather

{head}
{chr(10).join(weather)}

### Speed (CPU, AMD Ryzen 3 3250U, per whole image, excluding drawing)

| Method | Median ms | 95th percentile ms |
|---|---:|---:|
{speed}

## 3. YOLO configuration chosen on validation days

Selected: **{best['weights']} at {int(best['imgsz'])} px, confidence ≥ {best['conf']:g}, coverage ≥ {best['min_coverage']:g}**
(validation F1 {pct(best['f1'])} %). Best five of {len(grid)} configurations:

| Weights | Input px | Confidence | Coverage | Val F1 % | Median ms |
|---|---:|---:|---:|---:|---:|
{top_rows}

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
  {pct(m['methods']['yolo']['overall']['spaces']['recall'])} % against precision
  {pct(m['methods']['yolo']['overall']['spaces']['precision'])} %); the weakest camera is
  {worst_lot} (recall {pct(m['methods']['yolo']['by_lot'][worst_lot]['spaces']['recall'])} %), where cars are small and partly hidden.{edge_note}
* Uploaded images must be taken from the camera's viewpoint: the outlines are fixed.

## 5. Files

* `detection_metrics.json` — every number above; `test_predictions.csv.gz` — one row per space, image and method
* `yolo_validation_grid.csv` — every YOLO configuration tried on validation days
* `example_<lot>_<weather>_<method>.jpg` — annotated test images
* `../../models/yolo_config.json`, `../../models/detection_metrics_summary.json` — read by the AI service
"""
    (OUT / "phase6_report.md").write_text(md, encoding="utf-8")
    print(f"report: {OUT / 'phase6_report.md'}")


if __name__ == "__main__":
    main()
