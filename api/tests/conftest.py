import itertools
import os
import uuid

import cv2
import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.config import ROOT, settings

_ids = itertools.count(1)


@pytest.fixture(scope="session", autouse=True)
def database(tmp_path_factory):
    """A throwaway PostgreSQL, built by the real migration."""
    import pgserver

    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="delete")
    os.environ.update(DATABASE_URL=server.get_uri(), REDIS_URL="", S3_ENDPOINT="", DETECTOR="mock",
                      FILES_DIR=str(tmp_path_factory.mktemp("files")))
    settings.cache_clear()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, "head")
    command.check(cfg)  # fails if the models and the migration drift apart
    yield


@pytest.fixture(autouse=True)
def inline_jobs(monkeypatch):
    from app.services import jobs

    monkeypatch.setattr(jobs, "enqueue", jobs.run_detection)


def signed_in(plan: str = "business") -> TestClient:
    from app.db import factory
    from app.main import app
    from app.seed import create

    email = f"user{next(_ids)}-{uuid.uuid4().hex[:6]}@test.invalid"
    with factory()() as db:
        create(db, "Test org", email, "test-password", plan)
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "test-password"}).status_code == 200
    return client


@pytest.fixture
def client():
    return signed_in()


@pytest.fixture
def other():
    return signed_in()


def picture(seed: int = 1, level: int = 120) -> np.ndarray:
    """Sharp, well-lit, textured: passes the quality checks and can be aligned."""
    rng = np.random.default_rng(seed)
    image = np.full((960, 1280, 3), level, np.uint8)
    for _ in range(400):
        x, y = int(rng.integers(0, 1240)), int(rng.integers(0, 920))
        w, h = (int(v) for v in rng.integers(8, 60, 2))
        cv2.rectangle(image, (x, y), (x + w, y + h), [int(v) for v in rng.integers(0, 255, 3)], -1)
    return image


def jpeg(image: np.ndarray) -> bytes:
    return cv2.imencode(".jpg", image)[1].tobytes()


def vehicle(client) -> str:
    r = client.post("/api/v1/vehicles", json={"plate": uuid.uuid4().hex[:8], "make": "Test", "model": "Car"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def put(client, inspection_id, angle, image, **params):
    return client.put(f"/api/v1/inspections/{inspection_id}/photos/{angle}", params=params,
                      files={"file": ("p.jpg", jpeg(image), "image/jpeg")})


def captured(client, vehicle_id, kind="pickup", pickup_id=None, images=None) -> dict:
    """An inspection with four photos and mock detection done."""
    r = client.post("/api/v1/inspections",
                    json={"vehicle_id": vehicle_id, "kind": kind, "pickup_id": pickup_id})
    assert r.status_code == 201, r.text
    inspection_id = r.json()["id"]
    for i, angle in enumerate(("front", "back", "left", "right")):
        r = put(client, inspection_id, angle, (images or {}).get(angle, picture(i)))
        assert r.status_code == 200, r.text
    return r.json()


def finish(client, inspection: dict) -> dict:
    for photo in inspection["photos"]:
        for f in photo["findings"]:
            assert client.patch(f"/api/v1/findings/{f['id']}", json={}).status_code == 200
    r = client.post(f"/api/v1/inspections/{inspection['id']}/complete")
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    from app.services import limits

    limits._memory.clear()


def member(owner_client, role: str) -> TestClient:
    """Add a member of the given role to the owner's organisation and sign them in."""
    from app.main import app

    email = f"{role}-{uuid.uuid4().hex[:8]}@test.invalid"
    r = owner_client.post("/api/v1/members", json={"email": email, "role": role})
    assert r.status_code == 201, r.text
    client = TestClient(app)
    assert client.post("/api/v1/auth/login", json={"email": email, "password": r.json()["password"]}).status_code == 200
    return client
