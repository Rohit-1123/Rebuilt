import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2

from app.detector.mock import MockDetector
from app.services import jobs

from .conftest import captured, finish, picture, put, vehicle

SHAPE = [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]


def start(client):
    return client.post("/api/v1/inspections", json={"vehicle_id": vehicle(client), "kind": "pickup"}).json()["id"]


def test_quality_checks_and_override(client):
    inspection = start(client)
    for bad, word in ((cv2.GaussianBlur(picture(), (0, 0), 12), "blurry"), (picture(level=10) // 8, "dark")):
        r = put(client, inspection, "front", bad)
        assert r.status_code == 422
        assert any(word in p for p in r.json()["detail"]["problems"])
    r = put(client, inspection, "front", cv2.GaussianBlur(picture(), (0, 0), 12), force=True)
    assert r.json()["photos"][0]["quality_overridden"] is True
    junk = client.put(f"/api/v1/inspections/{inspection}/photos/front",
                      files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert junk.status_code == 422
    assert put(client, inspection, "engine", picture()).status_code == 422


def test_detection_and_retake(client):
    inspection = start(client)
    first = put(client, inspection, "front", picture(1)).json()["photos"][0]
    assert first["detection_status"] == "done" and first["mock"] and first["model_version"] == "mock-0"
    assert first["findings"][0]["model_version"] == "mock-0"
    second = put(client, inspection, "front", picture(2)).json()["photos"]
    assert len(second) == 1 and second[0]["id"] != first["id"]
    assert client.get(f"/api/v1/photos/{first['id']}/image").status_code == 404
    assert client.get(f"/api/v1/photos/{second[0]['id']}/image").content[:2] == b"\xff\xd8"


def test_review_gates_completion(client):
    inspection = captured(client, vehicle(client))
    url = f"/api/v1/inspections/{inspection['id']}/complete"
    assert client.post(url).json()["detail"] == "Review every finding first."

    photo = inspection["photos"][0]
    model_finding = photo["findings"][0]
    other_type = "dent" if model_finding["damage_type"] != "dent" else "crack"
    fixed = client.patch(f"/api/v1/findings/{model_finding['id']}", json={"damage_type": other_type}).json()
    assert fixed["review_status"] == "corrected" and fixed["source"] == "model"
    added = client.post(f"/api/v1/photos/{photo['id']}/findings",
                        json={"damage_type": "scratch", "polygon": SHAPE}).json()
    assert added["source"] == "manual" and added["model_version"] == "manual" and added["confidence"] is None
    assert client.delete(f"/api/v1/findings/{added['id']}").status_code == 204
    assert client.patch(f"/api/v1/findings/{added['id']}", json={}).status_code == 404
    bad = {"damage_type": "scratch", "polygon": [[0, 0], [2, 0], [1, 1]]}
    assert client.post(f"/api/v1/photos/{photo['id']}/findings", json=bad).status_code == 422

    assert finish(client, inspection)["status"] == "completed"
    # Completed inspections are frozen.
    assert client.patch(f"/api/v1/findings/{model_finding['id']}", json={}).status_code == 409
    assert put(client, inspection["id"], "front", picture(9)).status_code == 409


def test_failed_detection_can_be_retried(client, monkeypatch):
    def boom(self, image):
        raise RuntimeError("model crashed")

    inspection = start(client)
    with monkeypatch.context() as m:
        m.setattr(MockDetector, "detect", boom)
        photo = put(client, inspection, "front", picture()).json()["photos"][0]
    assert photo["detection_status"] == "failed" and "crashed" not in photo["detection_error"]
    assert client.post(f"/api/v1/photos/{photo['id']}/detect").status_code == 202
    again = client.get(f"/api/v1/inspections/{inspection}").json()["photos"][0]
    assert again["detection_status"] == "done" and again["findings"]


def test_retake_while_detection_is_running(client, monkeypatch):
    """Detection and a retake must lock rows in the same order, or one of them dies in a deadlock."""
    queued, running, resume = [], threading.Event(), threading.Event()

    class Slow(MockDetector):
        def detect(self, image):
            running.set()
            resume.wait(10)
            return super().detect(image)

    monkeypatch.setattr(jobs, "enqueue", queued.append)
    monkeypatch.setattr(jobs, "get_detector", Slow)
    body = {"vehicle_id": vehicle(client), "kind": "pickup"}
    inspection_id = client.post("/api/v1/inspections", json=body).json()["id"]
    assert put(client, inspection_id, "front", picture(1)).status_code == 200

    with ThreadPoolExecutor(2) as pool:
        detection = pool.submit(jobs.run_detection, queued[0])
        assert running.wait(10)
        retake = pool.submit(put, client, inspection_id, "front", picture(2))
        time.sleep(1)  # let the retake reach the database locks
        resume.set()
        assert retake.result().status_code == 200
        detection.result()
