"""AI detection API. The separate AI service is replaced by a fake that records
what it receives, so these tests check the backend's own behaviour: RBAC,
validation, storage, applying results to spaces, and honest failure when the
service is unavailable. (The real service is tested in ai/tests and end-to-end.)"""
import base64
import io

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models import DetectionRun, OccupancyRecord, ParkingSpace, SpaceStatus
from app.services import ai_client
from app.services.ai_client import AIServiceError

SQUARE = [[0.1, 0.1], [0.2, 0.1], [0.2, 0.3], [0.1, 0.3]]
JPEG = b"\xff\xd8\xff\xe0fake-jpeg"  # the fake service does not decode it
LAYOUT = {"camera_id": "pklot-ufpr05", "lot": "UFPR05", "dataset": "PKLot", "name": "UFPR05 — 5th floor view",
          "site": "Federal University of Paraná, Curitiba (Brazil)",
          "spaces": [{"code": f"S{i:03d}", "polygon": SQUARE} for i in (1, 2, 3)]}
SAMPLE = {"id": "pklot-ufpr05/2013-03-13_07_25_01", "camera_id": "pklot-ufpr05",
          "file": "pklot-ufpr05/2013-03-13_07_25_01.jpg", "weather": "sunny", "taken_at": "2013-03-13 07:25:01",
          "split": "test", "labels": {"S001": 1, "S002": 0, "S003": None}}


class FakeAI:
    def __init__(self, occupied_codes=("S-01",)):
        self.occupied_codes = set(occupied_codes)
        self.calls = []

    def detect(self, data, filename, content_type, spaces, method):
        self.calls.append({"spaces": spaces, "method": method, "content_type": content_type})
        res = [{"id": s["id"], "code": s["code"], "occupied": s["code"] in self.occupied_codes, "score": 0.9}
               for s in spaces]
        n = sum(r["occupied"] for r in res)
        out = {"method": method, "model": {"name": "mobilenet_v3_small", "version": "phase5-ep9",
                                            "trained_by_us": method == "classifier"},
               "total_spaces": len(res), "occupied": n, "free": len(res) - n,
               "occupancy_rate": round(n / len(res), 4), "inference_ms": 12.5, "image_size": [1280, 720],
               "spaces": res, "annotated_jpeg_b64": base64.b64encode(b"annotated").decode(),
               "source": {"kind": "video" if content_type.startswith("video") else "image"}}
        if content_type.startswith("video"):
            out["timeline"] = [{"t_seconds": 0.0, "occupied": n, "free": len(res) - n, "occupancy_rate": 0.33}]
            out["source"] |= {"frames_analysed": 1, "result_frame_t_seconds": 0.0}
        return out


@pytest.fixture
def fake_ai(monkeypatch, tmp_path):
    fake = FakeAI()
    monkeypatch.setattr(ai_client, "detect", fake.detect)
    monkeypatch.setattr(ai_client, "info", lambda: {"classifier": {"loaded": True}})
    monkeypatch.setattr(ai_client, "cameras", lambda: [{**{k: v for k, v in LAYOUT.items() if k != "spaces"},
                                                        "spaces": 3}])
    monkeypatch.setattr(ai_client, "camera", lambda cid: LAYOUT if cid == "pklot-ufpr05" else
                        (_ for _ in ()).throw(AIServiceError("unknown camera", 404)))
    monkeypatch.setattr(ai_client, "samples", lambda cid=None: [SAMPLE])
    monkeypatch.setattr(ai_client, "sample_image", lambda f: JPEG)
    monkeypatch.setattr(get_settings(), "media_dir", tmp_path)
    return fake


@pytest.fixture
def camera_location(location, client, admin_headers):
    """The 3-space test location, with an outline on every space."""
    for s in location["spaces"]:
        r = client.patch(f"/api/v1/spaces/{s['id']}", json={"polygon": SQUARE}, headers=admin_headers)
        assert r.status_code == 200, r.text
    return location


def _run(client, headers, loc_id, **form):
    files = form.pop("files", {"file": ("lot.jpg", io.BytesIO(JPEG), "image/jpeg")})
    return client.post("/api/v1/ai/detections", data={"location_id": loc_id, **form}, files=files, headers=headers)


def test_only_admins_can_use_ai_endpoints(client, client_headers, fake_ai, camera_location):
    assert client.get("/api/v1/ai/status").status_code == 401
    assert client.get("/api/v1/ai/status", headers=client_headers).status_code == 403
    assert _run(client, client_headers, camera_location["id"]).status_code == 403
    assert client.get("/api/v1/ai/detections", headers=client_headers).status_code == 403


def test_status_reports_an_unreachable_service_without_failing(client, admin_headers, monkeypatch):
    def down():
        raise AIServiceError("The AI service is not reachable")
    monkeypatch.setattr(ai_client, "info", down)
    r = client.get("/api/v1/ai/status", headers=admin_headers)
    assert r.status_code == 200 and r.json() == {"available": False, "error": "The AI service is not reachable",
                                                 "info": None}


def test_detection_is_stored_with_images_and_not_applied_by_default(client, admin_headers, fake_ai,
                                                                    camera_location, db, tmp_path):
    r = _run(client, admin_headers, camera_location["id"])
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["total_spaces"], d["occupied_count"], d["free_count"]) == (3, 1, 2)
    assert d["mode"] == "REAL" and d["source_kind"] == "image" and d["applied_to_spaces"] is False
    # the backend sent every outlined space, with the database ids
    sent = fake_ai.calls[0]["spaces"]
    assert [s["code"] for s in sent] == ["S-01", "S-02", "S-03"] and all(s["polygon"] == SQUARE for s in sent)
    run = db.get(DetectionRun, d["id"])
    assert (tmp_path / run.source_image_path).read_bytes() == JPEG
    assert (tmp_path / run.annotated_image_path).read_bytes() == b"annotated"
    img = client.get(f"/api/v1/ai/detections/{d['id']}/image", headers=admin_headers)
    assert img.status_code == 200 and img.content == b"annotated"
    src = client.get(f"/api/v1/ai/detections/{d['id']}/image?kind=source", headers=admin_headers)
    assert src.content == JPEG
    # statuses untouched, no occupancy record
    assert {s.status for s in db.scalars(select(ParkingSpace))} == {SpaceStatus.FREE}
    assert db.scalar(select(OccupancyRecord)) is None


def test_applying_updates_spaces_and_records_occupancy(client, admin_headers, fake_ai, camera_location, db):
    r = _run(client, admin_headers, camera_location["id"], apply_to_spaces="true")
    assert r.status_code == 201, r.text
    assert r.json()["results"]["status_changes"] == 1
    status = {s.code: s.status for s in db.scalars(select(ParkingSpace))}
    assert status == {"S-01": SpaceStatus.OCCUPIED, "S-02": SpaceStatus.FREE, "S-03": SpaceStatus.FREE}
    rec = db.scalar(select(OccupancyRecord))
    assert (rec.occupied_count, rec.total_count, rec.source.value) == (1, 3, "AI_DETECTION")


def test_out_of_service_and_unoutlined_spaces_are_not_analysed(client, admin_headers, fake_ai, location):
    s1, s2, s3 = location["spaces"]
    client.patch(f"/api/v1/spaces/{s1['id']}", json={"polygon": SQUARE}, headers=admin_headers)
    client.patch(f"/api/v1/spaces/{s2['id']}", json={"polygon": SQUARE, "status": "OUT_OF_SERVICE"},
                 headers=admin_headers)
    r = _run(client, admin_headers, location["id"], apply_to_spaces="true")
    assert r.status_code == 201, r.text
    assert [s["code"] for s in fake_ai.calls[0]["spaces"]] == ["S-01"]
    assert r.json()["total_spaces"] == 1


def test_location_without_outlines_is_refused(client, admin_headers, fake_ai, location):
    r = _run(client, admin_headers, location["id"])
    assert r.status_code == 409 and "outline" in r.json()["detail"]


@pytest.mark.parametrize("form,status", [
    ({"method": "magic"}, 422),
    ({"files": {"file": ("a.txt", io.BytesIO(b"hello"), "text/plain")}}, 415),
    ({"files": {"file": ("a.jpg", io.BytesIO(b""), "image/jpeg")}}, 422),
    ({"files": {}}, 422),                                   # neither file nor sample
    ({"sample_id": SAMPLE["id"]}, 422),                     # both file and sample
])
def test_invalid_requests(client, admin_headers, fake_ai, camera_location, form, status):
    assert _run(client, admin_headers, camera_location["id"], **form).status_code == status


def test_unknown_location_and_service_errors(client, admin_headers, fake_ai, camera_location, monkeypatch):
    assert _run(client, admin_headers, 9999).status_code == 404

    def down(*a, **k):
        raise AIServiceError("The AI service is not reachable")
    monkeypatch.setattr(ai_client, "detect", down)
    r = _run(client, admin_headers, camera_location["id"])
    assert r.status_code == 503 and "not reachable" in r.json()["detail"]


def test_camera_location_from_layout_and_sample_run_with_agreement(client, admin_headers, fake_ai, db):
    cams = client.get("/api/v1/ai/cameras", headers=admin_headers).json()
    assert cams[0]["camera_id"] == "pklot-ufpr05" and cams[0]["location_id"] is None
    r = client.post("/api/v1/ai/cameras/pklot-ufpr05/location", headers=admin_headers)
    assert r.status_code == 201, r.text
    loc = r.json()
    assert loc["camera_id"] == "pklot-ufpr05" and loc["is_24h"]
    assert client.post("/api/v1/ai/cameras/pklot-ufpr05/location", headers=admin_headers).status_code == 409
    assert client.post("/api/v1/ai/cameras/nope/location", headers=admin_headers).status_code == 404
    assert client.get("/api/v1/ai/cameras", headers=admin_headers).json()[0]["location_id"] == loc["id"]
    spaces = db.scalars(select(ParkingSpace).where(ParkingSpace.location_id == loc["id"])).all()
    assert sorted(s.code for s in spaces) == ["S001", "S002", "S003"] and all(s.polygon == SQUARE for s in spaces)

    samples = client.get("/api/v1/ai/samples", params={"location_id": loc["id"]}, headers=admin_headers).json()
    assert samples[0]["id"] == SAMPLE["id"] and "labels" not in samples[0]
    fake_ai.occupied_codes = {"S001"}
    r = client.post("/api/v1/ai/detections", headers=admin_headers,
                    data={"location_id": loc["id"], "sample_id": SAMPLE["id"]})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["source_kind"] == "sample"
    # S001 occupied (label 1) and S002 free (label 0) agree; S003 has no label and is not scored
    assert d["agreement"] == {"agree": 2, "labelled": 2, "reference": "official PKLot annotation"}
    r = client.post("/api/v1/ai/detections", headers=admin_headers,
                    data={"location_id": loc["id"], "sample_id": "pklot-ufpr05/unknown"})
    assert r.status_code == 404


def test_video_and_yolo_runs_and_history(client, admin_headers, fake_ai, camera_location):
    r = _run(client, admin_headers, camera_location["id"], method="yolo",
             files={"file": ("clip.mp4", io.BytesIO(b"video-bytes"), "video/mp4")})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["method"] == "yolo" and d["source_kind"] == "video" and d["results"]["timeline"]
    assert d["results"]["model"]["trained_by_us"] is False
    _run(client, admin_headers, camera_location["id"])
    page = client.get("/api/v1/ai/detections", headers=admin_headers).json()
    assert page["total"] == 2 and page["items"][0]["location_name"] == "Test Parking"
    assert "results" not in page["items"][0]
    one = client.get(f"/api/v1/ai/detections/{d['id']}", headers=admin_headers).json()
    assert one["results"]["source"]["frames_analysed"] == 1
    assert client.get("/api/v1/ai/detections/999", headers=admin_headers).status_code == 404
