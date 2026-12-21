import uuid

import cv2
import numpy as np

from app.services import compare, report

from .conftest import captured, finish, picture, vehicle


def pair(client, return_images=None):
    car = vehicle(client)
    pickup = finish(client, captured(client, car))
    ret = captured(client, car, "return", pickup["id"], return_images)
    return pickup, ret


def test_same_damage_is_existing_and_added_damage_is_new(client):
    pickup, ret = pair(client)
    url = f"/api/v1/inspections/{ret['id']}/comparison"
    assert client.post(url).status_code == 409  # not completed yet
    photo = ret["photos"][0]
    corner = [[0.02, 0.02], [0.08, 0.02], [0.08, 0.08]]
    added = client.post(f"/api/v1/photos/{photo['id']}/findings",
                        json={"damage_type": "dent", "polygon": corner}).json()
    finish(client, ret)
    result = client.post(url).json()
    verdicts = {i["return_finding_id"]: i["verdict"] for i in result["items"]}
    assert verdicts.pop(added["id"]) == "possibly_new"
    assert set(verdicts.values()) == {"existing"} and len(verdicts) == 4
    assert client.post(url).json()["id"] == result["id"]
    item = result["items"][0]
    changed = client.patch(f"/api/v1/comparison-items/{item['id']}", json={"verdict": "uncertain"}).json()
    assert changed["verdict"] == "uncertain" and changed["decided_by"]


def test_unrelated_photos_are_uncertain(client):
    _, ret = pair(client, {a: picture(100 + i) for i, a in enumerate(("front", "back", "left", "right"))})
    finish(client, ret)
    result = client.post(f"/api/v1/inspections/{ret['id']}/comparison").json()
    assert result["items"] and {i["verdict"] for i in result["items"]} == {"uncertain"}


def test_alignment_follows_a_shifted_camera():
    pickup = picture(3)
    moved = cv2.warpAffine(pickup, np.float32([[1, 0, 60], [0, 1, 40]]), (1280, 960))
    h = compare.align(pickup, moved)
    assert h is not None
    x, y = compare.warp([[0.5, 0.5]], h)[0]
    assert abs(x - (0.5 - 60 / 1280)) < 0.005 and abs(y - (0.5 - 40 / 960)) < 0.005


def test_blur_destroys_detail():
    image = picture()
    out = report.blur(image, [{"kind": "plate", "box": [0.25, 0.25, 0.5, 0.5]}])
    assert out[240:720, 320:960].std() < image[240:720, 320:960].std() / 2
    assert (out[:200] == image[:200]).all()


def test_report_needs_blur_confirmation(client):
    inspection = finish(client, captured(client, vehicle(client)))
    url = f"/api/v1/inspections/{inspection['id']}/report"
    assert client.post(url).status_code == 409
    for photo in inspection["photos"]:
        boxes = {"redactions": [{"kind": "plate", "box": [0.4, 0.7, 0.2, 0.1]}]}
        assert client.put(f"/api/v1/photos/{photo['id']}/redactions", json=boxes).status_code == 204
    made = client.post(url)
    assert made.status_code == 201, made.text
    pdf = client.get(f"/api/v1/reports/{made.json()['id']}")
    assert pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert client.get(f"/api/v1/reports/{uuid.uuid4()}").status_code == 404
