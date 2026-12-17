"""AI detection service: auth, validation and real detections on the bundled
test-day sample images (scored against their official PKLot labels)."""
import json
import os

import cv2
import numpy as np
import pytest

from service.settings import ASSETS, MODELS

pytestmark = pytest.mark.skipif(
    not (MODELS / "occupancy_mobilenet_v3_small.pt").exists() or not (ASSETS / "samples" / "index.json").exists(),
    reason="model or service assets not built")

KEY = "test-key-0123456789abcdefghijkl"


@pytest.fixture(scope="module")
def client():
    os.environ["AI_SERVICE_API_KEY"] = KEY
    from fastapi.testclient import TestClient
    from service.app import app
    with TestClient(app) as c:
        yield c


H = {"X-API-Key": KEY}


def _layout(client, cam):
    return client.get(f"/cameras/{cam}", headers=H).json()


def _spaces(layout):
    return json.dumps([{"id": i, "code": s["code"], "polygon": s["polygon"]} for i, s in enumerate(layout["spaces"])])


def _sample_bytes(client, s):
    r = client.get(f"/samples/{s['file']}", headers=H)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    return r.content


def test_health_is_public_everything_else_needs_the_key(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/info").status_code == 401
    assert client.get("/info", headers={"X-API-Key": "wrong"}).status_code == 401
    info = client.get("/info", headers=H).json()
    assert info["classifier"]["loaded"] and info["classifier"]["trained_by_us"]
    assert info["yolo"]["trained_by_us"] is False


def test_cameras_and_samples(client):
    cams = {c["camera_id"]: c for c in client.get("/cameras", headers=H).json()}
    assert {"pklot-ufpr04", "pklot-ufpr05", "pklot-pucpr"} <= set(cams)
    assert cams["pklot-ufpr05"]["spaces"] == 40
    assert client.get("/cameras/nope", headers=H).status_code == 404
    samples = client.get("/samples", headers=H).json()
    assert samples and all(s["split"] == "test" for s in samples)
    assert client.get("/samples/pklot-ufpr05/..%2F..%2Fsettings.py", headers=H).status_code == 404


def test_classifier_on_every_sample_matches_official_labels(client):
    agree = total = 0
    for s in client.get("/samples", headers=H).json():
        layout = _layout(client, s["camera_id"])
        r = client.post("/detect", headers=H, data={"spaces": _spaces(layout), "method": "classifier"},
                        files={"file": ("x.jpg", _sample_bytes(client, s), "image/jpeg")})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["occupied"] + d["free"] == d["total_spaces"] == len(layout["spaces"])
        assert d["occupancy_rate"] == round(d["occupied"] / d["total_spaces"], 4)
        img = cv2.imdecode(np.frombuffer(__import__("base64").b64decode(d["annotated_jpeg_b64"]), np.uint8), 1)
        assert img is not None and img.shape[1] == 1280
        for sp in d["spaces"]:
            lab = s["labels"].get(sp["code"])
            if lab is not None:
                total += 1
                agree += int(sp["occupied"] == bool(lab))
    assert total > 500
    assert agree / total > 0.97, f"agreement {agree}/{total}"


def test_yolo_method_is_labelled_pretrained(client):
    s = client.get("/samples", headers=H, params={"camera_id": "pklot-ufpr05"}).json()[0]
    r = client.post("/detect", headers=H, data={"spaces": _spaces(_layout(client, "pklot-ufpr05")), "method": "yolo"},
                    files={"file": ("x.jpg", _sample_bytes(client, s), "image/jpeg")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["model"]["trained_by_us"] is False and "vehicles_detected" in d


def test_video_upload_gives_a_timeline(client, tmp_path):
    samples = client.get("/samples", headers=H, params={"camera_id": "pklot-ufpr05"}).json()[:3]
    frames = [cv2.imdecode(np.frombuffer(_sample_bytes(client, s), np.uint8), 1) for s in samples]
    path = tmp_path / "clip.mp4"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 1, (1280, 720))
    for f in frames:
        vw.write(f)
    vw.release()
    r = client.post("/detect", headers=H, data={"spaces": _spaces(_layout(client, "pklot-ufpr05"))},
                    files={"file": ("clip.mp4", path.read_bytes(), "video/mp4")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"]["kind"] == "video" and len(d["timeline"]) == 3


@pytest.mark.parametrize("data,files,status", [
    ({"spaces": "[]"}, {"file": ("x.jpg", b"jpg", "image/jpeg")}, 422),
    ({"spaces": "not json"}, {"file": ("x.jpg", b"jpg", "image/jpeg")}, 422),
    ({"spaces": '[{"polygon": [[0,0],[1,0],[1,1],[0,1]]}]', "method": "magic"},
     {"file": ("x.jpg", b"jpg", "image/jpeg")}, 422),
    ({"spaces": '[{"polygon": [[0,0],[1,0],[1,1],[0,1]]}]'}, {"file": ("x.jpg", b"not an image", "image/jpeg")}, 422),
    ({"spaces": '[{"polygon": [[0,0],[1,0],[1,1],[0,1]]}]'}, {"file": ("x.txt", b"hello", "text/plain")}, 415),
])
def test_detect_rejects_bad_input(client, data, files, status):
    assert client.post("/detect", headers=H, data=data, files=files).status_code == status


def test_detect_rejects_out_of_range_polygons_and_large_files(client):
    s = client.get("/samples", headers=H).json()[0]
    img = _sample_bytes(client, s)
    bad = json.dumps([{"polygon": [[0, 0], [5, 0], [5, 5], [0, 5]]}])  # pixels, not normalised
    assert client.post("/detect", headers=H, data={"spaces": bad},
                       files={"file": ("x.jpg", img, "image/jpeg")}).status_code == 422
    from service.app import state
    old = state.settings.max_image_mb
    state.settings.max_image_mb = 0.01
    try:
        assert client.post("/detect", headers=H, data={"spaces": bad},
                           files={"file": ("x.jpg", img, "image/jpeg")}).status_code == 413
    finally:
        state.settings.max_image_mb = old


def test_forecast_endpoints(client):
    assert client.get("/forecast/info").status_code == 401
    info = client.get("/forecast/info", headers=H).json()
    assert info["trained_by_us"] and info["version"] and set(info["valid_hours"]) == set(info["series"])
    ev = info["evaluation"]
    assert ev["deployed"] == info["kind"] and set(ev["test"][ev["deployed"]]["by_series_mae_pp"]) == set(info["series"])
    r = client.get("/forecast/pklot-ufpr05", params={"date": "2026-12-14"}, headers=H)
    assert r.status_code == 200
    body = r.json()
    assert body["day_type"] == "weekday" and body["model_version"] == info["version"]
    h = info["valid_hours"]["pklot-ufpr05"]
    assert body["points"][0]["slot_min"] == h["first_slot_min"] and body["points"][-1]["slot_min"] == h["last_slot_min"]
    assert all(0 <= p["rate"] <= 1 for p in body["points"])
    sat = client.get("/forecast/pklot-ufpr05", params={"date": "2026-12-19"}, headers=H).json()
    assert sat["day_type"] == "weekend"
    assert client.get("/forecast/nope", params={"date": "2026-12-14"}, headers=H).status_code == 404
    assert client.get("/forecast/pklot-ufpr05", params={"date": "2026-13-01"}, headers=H).status_code == 422
    assert client.get("/forecast/pklot-ufpr05", headers=H).status_code == 422
