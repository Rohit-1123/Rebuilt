"""Organisation separation, plus the optional Redis and S3 backends (against in-memory fakes)."""
import uuid

from app.config import settings

from .conftest import captured, finish, vehicle


def test_other_organisation_sees_nothing(client, other):
    car = vehicle(client)
    inspection = finish(client, captured(client, car))
    photo = inspection["photos"][0]
    finding = photo["findings"][0]["id"]
    for method, path, body in [
        ("get", f"/vehicles/{car}", None),
        ("get", f"/inspections/{inspection['id']}", None),
        ("get", f"/photos/{photo['id']}/image", None),
        ("patch", f"/findings/{finding}", {}),
        ("delete", f"/findings/{finding}", None),
        ("post", "/inspections", {"vehicle_id": car, "kind": "pickup"}),
        ("post", f"/inspections/{inspection['id']}/report", None),
        ("put", f"/photos/{photo['id']}/redactions", {"redactions": []}),
    ]:
        r = other.request(method, "/api/v1" + path, json=body)
        assert r.status_code == 404, (method, path, r.status_code)
    assert other.get("/api/v1/vehicles").json() == []


def test_rq_queue_receives_the_job(monkeypatch):
    import fakeredis
    import redis
    from rq import Queue

    from app.services import jobs

    monkeypatch.undo()  # restore the real enqueue
    server = fakeredis.FakeRedis()
    monkeypatch.setattr(redis.Redis, "from_url", lambda url: server)
    monkeypatch.setattr(settings(), "redis_url", "redis://fake")
    run_id = uuid.uuid4()
    jobs.enqueue(run_id)
    job = Queue("detection", connection=server).jobs[0]
    assert job.func_name == "app.services.jobs.run_detection" and list(job.args) == [run_id]


def test_s3_storage(monkeypatch):
    from moto import mock_aws

    from app import storage

    with mock_aws():
        import boto3

        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="rebuilt")
        monkeypatch.setattr(storage, "_s3", lambda: client)
        monkeypatch.setattr(settings(), "s3_endpoint", "http://fake")
        storage.put("a/b.jpg", b"data")
        assert storage.get("a/b.jpg") == b"data"
        storage.delete("a/b.jpg")
        assert client.list_objects_v2(Bucket="rebuilt")["KeyCount"] == 0


def test_other_organisation_cannot_touch_drafts_or_comparisons(client, other):
    car = vehicle(client)
    pickup = finish(client, captured(client, car))
    ret = finish(client, captured(client, car, "return", pickup["id"]))
    comparison = client.post(f"/api/v1/inspections/{ret['id']}/comparison").json()
    draft = captured(client, car)
    photo = draft["photos"][0]["id"]
    shape = {"damage_type": "dent", "polygon": [[0, 0], [0.1, 0], [0.1, 0.1]]}
    for method, path, body in [
        ("get", f"/comparisons/{comparison['id']}", None),
        ("patch", f"/comparison-items/{comparison['items'][0]['id']}", {"verdict": "existing"}),
        ("post", f"/inspections/{ret['id']}/comparison", None),
        ("post", f"/inspections/{draft['id']}/complete", None),
        ("post", f"/photos/{photo}/findings", shape),
        ("post", f"/photos/{photo}/detect", None),
    ]:
        r = other.request(method, "/api/v1" + path, json=body)
        assert r.status_code == 404, (method, path, r.status_code)
    # Their own vehicle cannot borrow our pickup either.
    body = {"vehicle_id": vehicle(other), "kind": "return", "pickup_id": pickup["id"]}
    assert other.post("/api/v1/inspections", json=body).status_code == 404
