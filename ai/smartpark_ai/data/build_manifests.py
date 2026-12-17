"""Index both datasets in one streaming pass each (RAM-light, nothing loaded whole).

    python -m smartpark_ai.data.build_manifests [--force]

For every patch: parse metadata from the path, take the official label,
decode the JPEG fully (detects corrupt files), record size + MD5 (exact
duplicate detection), and append the bytes to a pack file. PKLot full images
and their XML annotations are extracted for the detection work of Phase 6.
Outputs are written to *.tmp first and renamed at the end, so an interrupted
run never leaves files that look complete.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import tarfile
import time
import zipfile
from collections import Counter

from PIL import Image

from .. import config as C
from .pack import PackWriter
from .parsing import parse_cnr, parse_pklot_full, parse_pklot_patch, summarize_pklot_xml


def inspect_image(data: bytes) -> tuple[int, int, int]:
    """(width, height, ok) — ok=0 if the JPEG cannot be fully decoded."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            return im.width, im.height, 1
    except Exception:
        return 0, 0, 0


class _Progress:
    def __init__(self, label: str, every: int = 50_000):
        self.label, self.every, self.n, self.t0 = label, every, 0, time.time()

    def tick(self):
        self.n += 1
        if self.n % self.every == 0:
            print(f"  {self.label}: {self.n:,} images ({self.n / (time.time() - self.t0):,.0f}/s)", flush=True)


def build_cnr(writer: csv.writer) -> dict:
    stats = Counter()
    with zipfile.ZipFile(C.CNR_PATCHES_ZIP) as z:
        labels = {}
        for line in z.read("LABELS/all.txt").decode().splitlines():
            if line.strip():
                rel, lab = line.rsplit(" ", 1)
                labels[rel] = int(lab)
        # second, independent source of labels: the dataset CSV
        csv_labels = {}
        with open(C.CNR_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["image_url"].startswith("CNR-EXT/PATCHES/"):
                    csv_labels[row["image_url"][len("CNR-EXT/PATCHES/"):]] = int(row["occupancy"])
        seen = set()
        prog = _Progress("CNR-EXT")
        with PackWriter(C.CNR_PACK.with_suffix(".pack.tmp")) as pack:
            for info in z.infolist():
                if info.is_dir() or not info.filename.startswith("PATCHES/"):
                    continue
                rel = info.filename[len("PATCHES/"):]
                meta = parse_cnr(rel)
                if meta is None:
                    stats["unparsed_names"] += 1
                    continue
                label = labels.get(rel, -1)
                stats["no_label"] += label == -1
                if rel in csv_labels and csv_labels[rel] != label:
                    stats["label_mismatch_csv"] += 1
                stats["missing_in_csv"] += rel not in csv_labels
                data = z.read(info)
                w, h, ok = inspect_image(data)
                stats["corrupt"] += not ok
                off = pack.add(data)
                writer.writerow([f"cnr_ext:{rel}", meta["dataset"], meta["lot"], meta["camera"], meta["weather"],
                                 meta["date"], meta["time"], meta["slot"], label, w, h, len(data),
                                 hashlib.md5(data).hexdigest(), C.CNR_PACK.name, off, ok])
                seen.add(rel)
                stats["patches"] += 1
                prog.tick()
        stats["labels_without_file"] = len(set(labels) - seen)
        stats["labels_listed"] = len(labels)
    return dict(stats)


def build_pklot(writer: csv.writer) -> dict:
    stats = Counter()
    other = []
    full_rows, full_jpgs = [], set()
    prog = _Progress("PKLot")
    with PackWriter(C.PKLOT_PACK.with_suffix(".pack.tmp")) as pack, tarfile.open(C.PKLOT_TAR, "r|gz") as tf:
        for m in tf:
            if not m.isfile():
                continue
            if (meta := parse_pklot_patch(m.name)) is not None:
                data = tf.extractfile(m).read()
                w, h, ok = inspect_image(data)
                stats["corrupt"] += not ok
                off = pack.add(data)
                rel = m.name[len("PKLot/PKLotSegmented/"):]
                writer.writerow([f"pklot:{rel}", meta["dataset"], meta["lot"], meta["camera"], meta["weather"],
                                 meta["date"], meta["time"], meta["slot"], meta["label"], w, h, len(data),
                                 hashlib.md5(data).hexdigest(), C.PKLOT_PACK.name, off, ok])
                stats["patches"] += 1
                prog.tick()
            elif (fm := parse_pklot_full(m.name)) is not None:
                data = tf.extractfile(m).read()
                # destination built from regex-validated parts only (no path traversal possible)
                out = C.PKLOT_FULL_DIR / fm["lot"] / fm["weather"] / fm["date"] / f"{fm['stem']}.{fm['ext']}"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(data)
                key = (fm["lot"], fm["weather"], fm["date"], fm["stem"])
                if fm["ext"] == "jpg":
                    full_jpgs.add(key)
                    stats["full_images"] += 1
                else:
                    try:
                        s = summarize_pklot_xml(data)
                    except Exception:
                        stats["xml_unreadable"] += 1
                        continue
                    full_rows.append({"lot": fm["lot"], "weather": fm["weather"], "date": fm["date"],
                                      "time": fm["time"], "stem": fm["stem"], **s})
                    stats["full_xml"] += 1
            else:
                stats["other_files"] += 1
                if len(other) < 20:
                    other.append(m.name)
    for r in full_rows:
        r["has_image"] = int((r["lot"], r["weather"], r["date"], r["stem"]) in full_jpgs)
    stats["xml_without_image"] = sum(not r["has_image"] for r in full_rows)
    stats["images_without_xml"] = len(full_jpgs - {(r["lot"], r["weather"], r["date"], r["stem"]) for r in full_rows})
    tmp = C.FULL_MANIFEST.with_suffix(".tmp")
    with gzip.open(tmp, "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["lot", "weather", "date", "time", "stem", "n_spaces", "n_occupied",
                                          "n_free", "n_unlabelled", "has_image"])
        w.writeheader()
        w.writerows(sorted(full_rows, key=lambda r: (r["lot"], r["date"], r["time"])))
    os.replace(tmp, C.FULL_MANIFEST)
    out = dict(stats)
    out["other_examples"] = other
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="rebuild even if the outputs exist")
    args = ap.parse_args(argv)
    outputs = [C.MANIFEST, C.CNR_PACK, C.PKLOT_PACK, C.FULL_MANIFEST]
    if all(p.exists() for p in outputs) and not args.force:
        print("manifests already built (use --force to rebuild)")
        return
    C.INTERIM.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    tmp_manifest = C.MANIFEST.with_suffix(".tmp")
    with gzip.open(tmp_manifest, "wt", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(C.MANIFEST_COLUMNS)
        print("CNR-EXT …", flush=True)
        cnr = build_cnr(writer)
        print("PKLot …", flush=True)
        pk = build_pklot(writer)
    os.replace(C.CNR_PACK.with_suffix(".pack.tmp"), C.CNR_PACK)
    os.replace(C.PKLOT_PACK.with_suffix(".pack.tmp"), C.PKLOT_PACK)
    os.replace(tmp_manifest, C.MANIFEST)
    report = {"cnr_ext": cnr, "pklot": pk, "seconds": round(time.time() - t0)}
    C.REPORTS.mkdir(parents=True, exist_ok=True)
    (C.REPORTS / "build_manifests.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
