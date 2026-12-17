import io
import pickle

from PIL import Image

from smartpark_ai.data.build_manifests import inspect_image
from smartpark_ai.data.pack import PackReader, PackWriter
from smartpark_ai.data.parsing import parse_cnr, parse_pklot_full, parse_pklot_patch, summarize_pklot_xml


def test_parse_cnr():
    m = parse_cnr("SUNNY/2015-11-22/camera6/S_2015-11-22_12.18_C06_239.jpg")
    assert m == {"dataset": "cnr_ext", "lot": "CNR", "camera": "camera6", "weather": "sunny",
                 "date": "2015-11-22", "time": "12:18", "slot": 239}
    assert parse_cnr("OVERCAST/2015-12-03/camera1/O_2015-12-03_16.41_C01_224.jpg")["weather"] == "overcast"


def test_parse_cnr_rejects_inconsistent_or_unknown_names():
    assert parse_cnr("SUNNY/2015-11-22/camera6/S_2015-11-23_12.18_C06_239.jpg") is None  # date mismatch
    assert parse_cnr("SUNNY/2015-11-22/camera6/S_2015-11-22_12.18_C05_239.jpg") is None  # camera mismatch
    assert parse_cnr("FOGGY/2015-11-22/camera6/F_2015-11-22_12.18_C06_239.jpg") is None
    assert parse_cnr("../../etc/passwd") is None


def test_parse_pklot_patch():
    m = parse_pklot_patch("PKLot/PKLotSegmented/PUC/Rainy/2012-10-25/Occupied/2012-10-25_19_38_54#050.jpg")
    assert m == {"dataset": "pklot", "lot": "PUCPR", "camera": "PUCPR", "weather": "rainy", "date": "2012-10-25",
                 "time": "19:38:54", "slot": 50, "label": 1}
    e = parse_pklot_patch("PKLot/PKLotSegmented/UFPR05/Cloudy/2013-03-15/Empty/2013-03-15_08_15_02#040.jpg")
    assert (e["lot"], e["weather"], e["label"]) == ("UFPR05", "overcast", 0)
    assert parse_pklot_patch("PKLot/PKLotSegmented/PUC/Rainy/2012-10-25/Maybe/2012-10-25_19_38_54#050.jpg") is None


def test_parse_pklot_full_and_xml():
    f = parse_pklot_full("PKLot/PKLot/PUCPR/Sunny/2012-09-11/2012-09-11_15_16_58.xml")
    assert f["lot"] == "PUCPR" and f["ext"] == "xml" and f["stem"] == "2012-09-11_15_16_58"
    assert parse_pklot_full("PKLot/PKLot/../../x.jpg") is None
    xml = b'<parking id="x"><space id="1" occupied="1"/><space id="2" occupied="0"/><space id="3"/></parking>'
    assert summarize_pklot_xml(xml) == {"n_spaces": 3, "n_occupied": 1, "n_free": 1, "n_unlabelled": 1}


def _jpeg(color=(10, 20, 30), size=(12, 8)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def test_inspect_image_detects_corruption():
    good = _jpeg()
    assert inspect_image(good) == (12, 8, 1)
    assert inspect_image(good[: len(good) // 2])[2] == 0
    assert inspect_image(b"not an image")[2] == 0


def test_pack_roundtrip_and_pickle(tmp_path):
    blobs = [_jpeg((i, i, i)) for i in range(5)]
    with PackWriter(tmp_path / "a.pack") as w:
        offs = [w.add(b) for b in blobs]
    r = PackReader(tmp_path)
    assert [r.read("a.pack", o, len(b)) for o, b in zip(offs, blobs)] == blobs
    r2 = pickle.loads(pickle.dumps(r))  # what a data-loader worker receives
    assert r2.read("a.pack", offs[3], len(blobs[3])) == blobs[3]
    r.close()
    r2.close()
