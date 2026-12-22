"""Handover details, signature, extra photos, repair costs, recovery codes, backup button, phone capture."""
import json
import re
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app import backup, export_training, phone
from app.config import settings

from .conftest import captured, finish, jpeg, member, picture, put, vehicle

SHAPE = [[0.1, 0.1], [0.2, 0.1], [0.2, 0.2]]
STROKES = {"name": "Asha Rao", "strokes": [[[0.1, 0.5], [0.2, 0.4], [0.3, 0.6], [0.5, 0.5]], [[0.6, 0.6]]]}
DETAILS = {"customer_name": "Asha Rao", "booking_ref": "B-17", "odometer": 41200, "fuel": 6, "notes": "Two keys"}


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setattr(settings(), "local_app", True)


def test_handover_and_signature(client, other):
    pickup = captured(client, vehicle(client))
    url = f"/api/v1/inspections/{pickup['id']}"
    assert client.put(f"{url}/handover", json=DETAILS).json()["odometer"] == 41200
    assert client.put(f"{url}/handover", json={"fuel": 9}).status_code == 422
    assert other.put(f"{url}/handover", json=DETAILS).status_code == 404
    assert client.post(f"{url}/signature", json=STROKES).status_code == 409  # still a draft
    finish(client, pickup)
    assert client.put(f"{url}/handover", json=DETAILS).status_code == 409
    assert other.post(f"{url}/signature", json=STROKES).status_code == 404
    assert client.post(f"{url}/signature", json={"name": "A", "strokes": [[[0.1, 0.1]]]}).status_code == 422
    signed = client.post(f"{url}/signature", json=STROKES).json()
    assert signed["signed_name"] == "Asha Rao" and signed["signature"] == STROKES["strokes"]
    assert client.post(f"{url}/signature", json=STROKES).status_code == 409  # only once
    ret = client.post("/api/v1/inspections", json={"vehicle_id": pickup["vehicle_id"], "kind": "return",
                                                   "pickup_id": pickup["id"]}).json()
    assert ret["customer_name"] == "Asha Rao" and ret["odometer"] is None


def test_extra_photos_are_optional_removable_and_compared(client):
    car = vehicle(client)
    pickup = captured(client, car)
    put(client, pickup["id"], "roof", picture(20))
    assert client.delete(f"/api/v1/inspections/{pickup['id']}/photos/front").status_code == 409
    put(client, pickup["id"], "close_up_1", picture(21))
    removed = client.delete(f"/api/v1/inspections/{pickup['id']}/photos/close_up_1").json()
    assert [p["angle"] for p in removed["photos"]] == ["front", "back", "left", "right", "roof"]
    finish(client, removed)
    ret = captured(client, car, "return", pickup["id"])
    put(client, ret["id"], "roof", picture(20))
    ret = put(client, ret["id"], "close_up_1", picture(22)).json()
    finish(client, ret)
    items = client.post(f"/api/v1/inspections/{ret['id']}/comparison").json()["items"]
    assert {i["verdict"] for i in items if i["angle"] == "roof"} == {"existing"}
    close = [i for i in items if i["angle"] == "close_up_1"]
    assert close and close[0]["verdict"] == "uncertain" and "no pickup photo" in close[0]["reason"]


def test_costs_history_and_report(client, other):
    client.patch("/api/v1/organisation", json={"currency": "inr"})
    assert client.get("/api/v1/auth/me").json()["currency"] == "INR"
    assert client.patch("/api/v1/organisation", json={"currency": "rupee"}).status_code == 422
    assert member(client, "manager").patch("/api/v1/organisation", json={"currency": "USD"}).status_code == 403
    inspection = captured(client, vehicle(client))
    client.put(f"/api/v1/inspections/{inspection['id']}/handover", json=DETAILS)
    finding = inspection["photos"][0]["findings"][0]
    url = f"/api/v1/findings/{finding['id']}/assessment"
    body = {"severity": "minor", "repair_cost": 125050}
    assert client.put(url, json=body).status_code == 409  # not reviewed yet
    finish(client, inspection)
    client.post(f"/api/v1/inspections/{inspection['id']}/signature", json=STROKES)
    assert other.put(url, json=body).status_code == 404
    done = client.put(url, json=body).json()  # quotes may come after completion
    assert done["repair_cost"] == 125050 and done["review_status"] == "accepted"
    assert client.put(url, json={"repair_cost": -1}).status_code == 422
    for photo in inspection["photos"]:
        client.put(f"/api/v1/photos/{photo['id']}/redactions", json={"redactions": []})
    made = client.post(f"/api/v1/inspections/{inspection['id']}/report")
    assert made.status_code == 201, made.text
    assert client.get(f"/api/v1/reports/{made.json()['id']}").content.startswith(b"%PDF")


def test_recovery_code():
    from app.main import app

    client, email = TestClient(app), f"{uuid.uuid4().hex}@test.invalid"
    code = client.post("/api/v1/auth/signup", json={"organisation": "Org", "email": email,
                                                    "password": "first-password"}).json()["recovery_code"]
    fresh = TestClient(app)
    body = {"email": email, "code": code.lower().replace("-", " "), "new": "second-password"}
    assert fresh.post("/api/v1/auth/recover", json=body | {"code": "AAAA-BBBB"}).status_code == 401
    assert fresh.post("/api/v1/auth/recover", json=body | {"email": "no@test.invalid"}).status_code == 401
    again = fresh.post("/api/v1/auth/recover", json=body)
    assert again.status_code == 200 and again.json()["recovery_code"] != code
    assert client.get("/api/v1/auth/me").status_code == 401  # other devices are signed out
    assert TestClient(app).post("/api/v1/auth/recover", json=body).status_code == 401  # works once
    assert fresh.post("/api/v1/auth/recovery-code", json={"password": "wrong"}).status_code == 403
    assert fresh.post("/api/v1/auth/recovery-code", json={"password": "second-password"}).status_code == 200


def test_account_without_a_code_cannot_be_recovered(client):
    email = client.get("/api/v1/auth/me").json()["email"]
    for code in ("", "-"):
        r = client.post("/api/v1/auth/recover", json={"email": email, "code": code, "new": "second-password"})
        assert r.status_code == 401


def test_backup_button(client, local, monkeypatch, tmp_path):
    real = backup.backup
    monkeypatch.setattr(backup, "backup", lambda: real(tmp_path))
    assert member(client, "manager").post("/api/v1/backup").status_code == 403
    made = client.post("/api/v1/backup").json()
    assert made["size"] > 0 and made["path"].endswith(".zip")


def test_local_features_are_off_when_hosted(client):
    assert client.post("/api/v1/backup").status_code == 404
    assert client.post(f"/api/v1/inspections/{uuid.uuid4()}/phone").status_code == 404


def test_phone_capture(client, other, local, monkeypatch):
    """A real listener, on this PC only while testing."""
    monkeypatch.setattr(phone, "address", lambda: "127.0.0.1")
    config = phone.uvicorn.Config
    monkeypatch.setattr(phone.uvicorn, "Config", lambda app, **k: config(app, **k | {"host": "127.0.0.1"}))
    monkeypatch.setattr(settings(), "phone_port", 47892)
    body = {"vehicle_id": vehicle(client), "kind": "pickup"}
    inspection = client.post("/api/v1/inspections", json=body).json()["id"]
    assert other.post(f"/api/v1/inspections/{inspection}/phone").status_code == 404
    link = client.post(f"/api/v1/inspections/{inspection}/phone").json()
    assert re.match(r"^(M\d+ \d+h1v1h-1z)+$", link["qr_path"])
    url, file = link["url"], {"file": ("p.jpg", jpeg(picture()), "image/jpeg")}
    assert "Take photos" in httpx.get(url).text
    assert httpx.get(url + "/state").json() == {"open": True, "taken": []}
    assert httpx.put(f"{url}/photos/front", files=file, timeout=30).json()["taken"] == ["front"]
    assert httpx.get(url + "x").status_code == 404
    assert httpx.get(url.rsplit("/", 1)[0] + "/api/v1/vehicles").status_code == 404
    newer = client.post(f"/api/v1/inspections/{inspection}/phone").json()["url"]
    assert httpx.get(url + "/state").status_code == 404  # a new code ends the old one
    assert client.delete(f"/api/v1/inspections/{inspection}/phone").status_code == 204
    try:
        assert httpx.get(newer + "/state").status_code == 404
    except httpx.ConnectError:
        pass  # the listener has already closed


def test_training_export(client, tmp_path, monkeypatch):
    from app.detector import NoModel
    from app.routers import inspections
    from app.services import jobs

    monkeypatch.setattr(inspections, "get_detector", NoModel)
    monkeypatch.setattr(jobs, "get_detector", NoModel)
    inspection = captured(client, vehicle(client))
    photo = inspection["photos"][0]
    client.post(f"/api/v1/photos/{photo['id']}/findings", json={"damage_type": "dent", "polygon": SHAPE})
    finish(client, inspection)
    client.put(f"/api/v1/photos/{photo['id']}/redactions", json={"redactions": []})
    export_training.export(tmp_path / "set")
    found = [json.loads(f.read_text()) for f in (tmp_path / "set").glob("*/_annotations.coco.json")]
    images = [i["file_name"] for d in found for i in d["images"]]
    assert f"{photo['id']}.jpg" in images
    assert all(f"{p['id']}.jpg" not in images for p in inspection["photos"][1:])  # not checked for faces
    assert any(a["bbox"] == pytest.approx([128, 96, 128, 96]) for d in found for a in d["annotations"])
