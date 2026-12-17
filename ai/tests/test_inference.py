"""Inference geometry, YOLO matching and annotation (synthetic), plus a real-data
check that full-image crops reproduce the PKLot training patches."""
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import pandas as pd
import pytest

from smartpark_ai import config as C
from smartpark_ai.inference.annotate import draw
from smartpark_ai.inference.geometry import crop_quad, normalise, polygon_to_quad_px, rect_to_quad_px, to_pixels
from smartpark_ai.inference.pklot_layout import parse_xml
from smartpark_ai.inference.vehicles import coverage


def test_rect_quad_is_portrait_and_has_the_rect_size():
    for w, h, a in [(40, 80, 0), (80, 40, 0), (93, 154, -31), (154, 93, 59)]:
        q = rect_to_quad_px(200, 150, w, h, a)
        top, side = np.linalg.norm(q[1] - q[0]), np.linalg.norm(q[3] - q[0])
        assert side >= top  # portrait
        assert sorted([round(top), round(side)]) == sorted([w, h])
        assert np.allclose(q.mean(0), [200, 150])


def test_axis_aligned_crop_follows_getRectSubPix_convention():
    # the PKLot patches were cut with getRectSubPix; the crop must use the same pixel grid
    img = np.random.default_rng(0).integers(0, 255, (100, 120, 3), dtype=np.uint8)
    q = np.array([[10, 20], [40, 20], [40, 80], [10, 80]], float)
    ref = cv2.getRectSubPix(img, (30, 60), (25, 50))
    out = crop_quad(img, q)
    assert out.shape == ref.shape
    assert np.abs(out.astype(int) - ref.astype(int)).max() <= 1


def test_polygon_to_quad_and_normalisation():
    pts = [[10, 10], [50, 12], [52, 90], [30, 95], [8, 88]]  # five points -> min-area rectangle
    q = polygon_to_quad_px(pts)
    assert q.shape == (4, 2)
    n = normalise(q, 100, 100)
    assert np.allclose(to_pixels(n, 100, 100), q, atol=1e-3)
    with pytest.raises(ValueError):
        to_pixels([[0, 0], [2, 0], [2, 2]], 10, 10)  # not normalised
    with pytest.raises(ValueError):
        polygon_to_quad_px([[0, 0], [1, 1]])


def test_coverage_of_spaces_by_vehicle_boxes():
    spaces = [np.array([[0, 0], [10, 0], [10, 20], [0, 20]], float),
              np.array([[20, 0], [30, 0], [30, 20], [20, 20]], float)]
    boxes = np.array([[0, 0, 10, 10, 0.9, 2]], np.float32)  # covers the top half of space 1
    assert np.allclose(coverage(spaces, boxes), [0.5, 0.0])
    assert np.allclose(coverage(spaces, np.zeros((0, 6), np.float32)), [0, 0])


def test_parse_xml_keeps_unlabelled_spaces_as_none(tmp_path):
    p = tmp_path / "x.xml"
    p.write_text("""<parking id="t">
      <space id="2" occupied="1"><rotatedRect><center x="100" y="100"/><size w="40" h="80"/><angle d="0"/></rotatedRect></space>
      <space id="1"><rotatedRect><center x="300" y="100"/><size w="40" h="80"/><angle d="10"/></rotatedRect></space>
      <space id="3" occupied="0"/></parking>""")
    s = parse_xml(p)
    assert [x["id"] for x in s] == [1, 2]          # sorted, space without geometry skipped
    assert [x["label"] for x in s] == [None, 1]    # missing value is None, never "free"


def test_annotation_keeps_image_size():
    img = np.zeros((200, 300, 3), np.uint8)
    q = [np.array([[10, 10], [60, 10], [60, 90], [10, 90]], float)]
    out = draw(img, q, [True], ["S001"], "1/1 occupied")
    assert out.shape == img.shape and out.any()


@pytest.mark.skipif(not C.FULL_MANIFEST.exists() or not C.MANIFEST.exists(), reason="PKLot data not built")
def test_full_image_crops_reproduce_the_training_patches():
    from smartpark_ai.data.pack import PackReader
    man = pd.read_csv(C.MANIFEST, usecols=["dataset", "lot", "date", "time", "slot", "width", "height",
                                           "pack", "offset", "nbytes"])
    man = man[man.dataset == "pklot"]
    full = pd.read_csv(C.FULL_MANIFEST)
    reader = PackReader(C.INTERIM)
    corrs, exact = [], []
    for lot in ("UFPR04", "UFPR05", "PUCPR"):
        r = full[(full.lot == lot) & (full.has_image == 1)].sample(2, random_state=3)
        for row in r.itertuples():
            stem = C.PKLOT_FULL_DIR / lot / row.weather / row.date / row.stem
            img = cv2.imread(f"{stem}.jpg")
            pm = man[(man.lot == lot) & (man.date == row.date) & (man.time == row.time)]
            pm = pm.drop_duplicates("slot", keep=False).set_index("slot")
            for s in parse_xml(stem.with_suffix(".xml")):
                if s["id"] not in pm.index:
                    continue
                p = pm.loc[s["id"]]
                patch = cv2.imdecode(np.frombuffer(reader.read(p["pack"], p["offset"], p["nbytes"]), np.uint8), 1)
                c = crop_quad(img, to_pixels(s["polygon"], 1280, 720))
                exact.append(c.shape[:2] == patch.shape[:2])
                a, b = (cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.float32) for x in (c, patch))
                a, b = a - a.mean(), b - b.mean()
                corrs.append(float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6)))
    assert len(corrs) > 200
    assert all(exact)                         # same patch size as the dataset
    assert np.median(corrs) > 0.99            # same pixels (up to JPEG re-encoding)
