import json
import time
import uuid

import pytest
import stripe
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import backup, storage
from app.config import settings
from app.db import factory, set_tenant
from app.main import app
from app.models import AuditEntry, Organisation, Photo, Vehicle

from .conftest import captured, finish, member, signed_in, vehicle


def org_of(client) -> uuid.UUID:
    email = client.get("/api/v1/auth/me").json()["email"]
    with factory()() as db:
        return db.execute(text("SELECT org_id FROM users WHERE email = :e"), {"e": email}).scalar_one()


def test_database_itself_blocks_other_organisations(client, other):
    vehicle(client)
    theirs = vehicle(other)
    mine_org, their_org = org_of(client), org_of(other)
    with factory()() as db:
        set_tenant(db, mine_org)
        # No WHERE org_id anywhere: row-level security alone must filter these.
        assert {v.org_id for v in db.scalars(select(Vehicle))} == {mine_org}
        assert {o.org_id for o in db.scalars(select(Organisation))} == {mine_org}
        assert db.execute(text("UPDATE vehicles SET make = 'x' WHERE id = :i"), {"i": theirs}).rowcount == 0
        assert db.execute(text("DELETE FROM vehicles WHERE id = :i"), {"i": theirs}).rowcount == 0
        db.commit()
        # The restriction survives the commit.
        assert {v.org_id for v in db.scalars(select(Vehicle))} == {mine_org}
        with pytest.raises(DBAPIError, match="row-level security"):
            db.add(Vehicle(org_id=their_org, plate="X", make="x", model="x"))
            db.commit()


def test_audit_log_is_append_only_for_the_app(client):
    vehicle(client)
    for statement in ("DELETE FROM audit_log", "UPDATE audit_log SET action = 'x'"):
        with factory()() as db:
            set_tenant(db, org_of(client))
            with pytest.raises(DBAPIError, match="permission denied"):
                db.execute(text(statement))
    actions = [e["action"] for e in client.get("/api/v1/audit").json()]
    assert "vehicle.created" in actions and "auth.login" in actions


def test_roles(client):
    boss, inspector = member(client, "manager"), member(client, "inspector")
    car = vehicle(inspector)
    assert inspector.get("/api/v1/members").status_code == 403
    assert inspector.get("/api/v1/audit").status_code == 403
    assert inspector.delete(f"/api/v1/vehicles/{car}").status_code == 403
    assert boss.post("/api/v1/members", json={"email": "x@test.invalid", "role": "owner"}).status_code == 403
    assert boss.post("/api/v1/billing/checkout", json={"plan": "pro"}).status_code == 403
    people = {m["role"]: m["id"] for m in client.get("/api/v1/members").json()}
    assert boss.delete(f"/api/v1/members/{people['owner']}").status_code == 403
    assert client.delete(f"/api/v1/members/{people['owner']}").status_code == 409  # not yourself
    assert boss.delete(f"/api/v1/vehicles/{car}").status_code == 204
    assert boss.delete(f"/api/v1/members/{people['inspector']}").status_code == 204
    assert inspector.get("/api/v1/auth/me").status_code == 401


def test_other_organisation_cannot_manage_members_or_disputes(client, other):
    person = member(client, "inspector")
    person_id = person.get("/api/v1/auth/me").json()["id"]
    inspection = finish(client, captured(client, vehicle(client)))
    dispute = client.post(f"/api/v1/inspections/{inspection['id']}/disputes", json={"reason": "Not ours"}).json()
    for method, path, body in [
        ("patch", f"/members/{person_id}", {"reset_password": True}),
        ("delete", f"/members/{person_id}", None),
        ("post", f"/disputes/{dispute['id']}/resolve", {"resolution": "x"}),
        ("post", f"/inspections/{inspection['id']}/disputes", {"reason": "x"}),
        ("delete", f"/inspections/{inspection['id']}", None),
        ("delete", f"/vehicles/{inspection['vehicle_id']}", None),
    ]:
        r = other.request(method, "/api/v1" + path, json=body)
        assert r.status_code == 404, (method, path, r.status_code)
    assert other.get("/api/v1/disputes").json() == []
    assert other.get("/api/v1/dashboard").json()["recent"] == []


def test_signup_and_password_change():
    client = TestClient(app)
    body = {"organisation": "New Fleet", "email": f"{uuid.uuid4().hex}@Test.invalid", "password": "long-enough-1"}
    made = client.post("/api/v1/auth/signup", json=body)
    assert made.status_code == 201 and made.json()["role"] == "owner" and made.json()["plan"] == "free"
    assert client.post("/api/v1/auth/signup", json=body).status_code == 409
    assert client.post("/api/v1/auth/signup", json=body | {"password": "short"}).status_code == 422
    elsewhere = TestClient(app)
    elsewhere.post("/api/v1/auth/login", json={"email": body["email"], "password": body["password"]})
    change = {"current": "long-enough-1", "new": "long-enough-2"}
    assert client.post("/api/v1/auth/password", json=change | {"current": "wrong"}).status_code == 403
    assert client.post("/api/v1/auth/password", json=change).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 200
    assert elsewhere.get("/api/v1/auth/me").status_code == 401


def test_dashboard_and_disputes(client):
    inspection = finish(client, captured(client, vehicle(client)))
    finding = inspection["photos"][0]["findings"][0]["id"]
    opened = client.post(f"/api/v1/inspections/{inspection['id']}/disputes",
                         json={"reason": "Scratch was there before", "finding_id": finding}).json()
    board = client.get("/api/v1/dashboard").json()
    assert (board["vehicles"], board["completed"], board["open_disputes"]) == (1, 1, 1)
    url = f"/api/v1/disputes/{opened['id']}/resolve"
    assert client.post(url, json={"resolution": "Confirmed at pickup"}).json()["status"] == "resolved"
    assert client.post(url, json={"resolution": "again"}).status_code == 409
    assert len(client.get("/api/v1/inspections", params={"status": "completed"}).json()) == 1


def test_plan_limits_and_simulated_billing(monkeypatch):
    monkeypatch.setattr(settings(), "billing", "simulated")
    client = signed_in("free")
    cars = [vehicle(client) for _ in range(3)]
    extra = {"plate": "FOUR", "make": "a", "model": "b"}
    assert client.post("/api/v1/vehicles", json=extra).status_code == 402
    for _ in range(10):
        r = client.post("/api/v1/inspections", json={"vehicle_id": cars[0], "kind": "pickup"})
        assert r.status_code == 201
    assert client.delete(f"/api/v1/inspections/{r.json()['id']}").status_code == 204
    # Deleting does not refund this month's usage.
    again = client.post("/api/v1/inspections", json={"vehicle_id": cars[0], "kind": "pickup"})
    assert again.status_code == 402
    assert client.post("/api/v1/billing/checkout", json={"plan": "pro"}).json() == {"url": None}
    assert client.post("/api/v1/vehicles", json=extra).status_code == 201


def test_nothing_is_limited_or_sold_when_billing_is_off():
    client = signed_in("free")
    for _ in range(4):
        vehicle(client)
    assert client.get("/api/v1/dashboard").json()["limits"] is None
    assert client.post("/api/v1/billing/checkout", json={"plan": "pro"}).status_code == 503


def test_stripe_webhook(monkeypatch):
    for name, value in (("billing", "stripe"), ("stripe_webhook_secret", "whsec_test"),
                        ("stripe_price_pro", "price_pro"), ("stripe_secret_key", "sk_live_nope")):
        monkeypatch.setattr(settings(), name, value)
    client = signed_in("free")
    assert client.post("/api/v1/billing/checkout", json={"plan": "pro"}).status_code == 503  # live key refused
    org_id = str(org_of(client))

    def send(kind, status, secret="whsec_test", live=False):
        payload = json.dumps({"id": "evt_1", "object": "event", "type": kind, "livemode": live, "data": {"object": {
            "id": "sub_1", "customer": "cus_1", "status": status, "metadata": {"org_id": org_id},
            "items": {"data": [{"price": {"id": "price_pro"}}]}}}})
        stamp = int(time.time())
        signature = stripe.WebhookSignature._compute_signature(f"{stamp}.{payload}", secret)
        return TestClient(app).post("/api/v1/billing/webhook", content=payload,
                                    headers={"stripe-signature": f"t={stamp},v1={signature}"})

    def plan():
        return client.get("/api/v1/auth/me").json()["plan"]

    assert send("customer.subscription.created", "active", secret="whsec_wrong").status_code == 400
    assert send("customer.subscription.created", "active", live=True).status_code == 400
    assert plan() == "free"
    assert send("customer.subscription.created", "active").status_code == 204 and plan() == "pro"
    assert send("customer.subscription.updated", "past_due").status_code == 204 and plan() == "free"


def test_login_rate_limit():
    client = TestClient(app)
    body = {"email": "nobody@test.invalid", "password": "x"}
    codes = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_deletion_removes_files(client):
    car = vehicle(client)
    pickup = finish(client, captured(client, car))
    ret = finish(client, captured(client, car, "return", pickup["id"]))
    client.post(f"/api/v1/inspections/{ret['id']}/comparison")
    assert client.delete(f"/api/v1/inspections/{pickup['id']}").status_code == 409  # has a return
    with factory()() as db:
        keys = db.scalars(select(Photo.storage_key).where(Photo.org_id == org_of(client))).all()
    assert len(keys) == 8 and all(storage.get(k) for k in keys)
    assert client.delete(f"/api/v1/vehicles/{car}").status_code == 204
    assert client.get(f"/api/v1/inspections/{ret['id']}").status_code == 404
    assert not any((settings().files_dir / k).exists() for k in keys)


def test_delete_organisation(client, other):
    finish(client, captured(client, vehicle(client)))
    vehicle(other)
    org_id = org_of(client)
    wrong = {"password": "test-password", "organisation": "Wrong"}
    assert client.request("DELETE", "/api/v1/organisation", json=wrong).status_code == 403
    right = wrong | {"organisation": "Test org"}
    assert client.request("DELETE", "/api/v1/organisation", json=right).status_code == 204
    with factory()() as db:
        for table in ("organisations", "users", "vehicles", "photos", "findings", "audit_log"):
            count = db.execute(text(f"SELECT count(*) FROM {table} WHERE org_id = :o"), {"o": org_id}).scalar_one()
            assert count == 0, table
    assert not list((settings().files_dir / str(org_id)).rglob("*.jpg"))
    assert len(other.get("/api/v1/vehicles").json()) == 1


def test_metrics_need_the_token(client, monkeypatch):
    assert client.get("/api/v1/metrics").status_code == 404
    monkeypatch.setattr(settings(), "metrics_token", "scrape-me")
    r = client.get("/api/v1/metrics", headers={"Authorization": "Bearer scrape-me"})
    assert r.status_code == 200 and "rebuilt_detection_runs" in r.text
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_backup_and_restore(client, tmp_path):
    inspection = finish(client, captured(client, vehicle(client)))
    with factory()() as db:
        key = db.get(Photo, uuid.UUID(inspection["photos"][0]["id"])).storage_key
        entries = len(db.scalars(select(AuditEntry.id)).all())
    archive = backup.backup(tmp_path)
    assert client.delete(f"/api/v1/vehicles/{inspection['vehicle_id']}").status_code == 204
    factory().kw["bind"].dispose()
    backup.restore(archive)
    assert client.get(f"/api/v1/inspections/{inspection['id']}").json()["status"] == "completed"
    assert storage.get(key)[:2] == b"\xff\xd8"
    with factory()() as db:
        assert len(db.scalars(select(AuditEntry.id)).all()) == entries
    # Row-level security came back with the restore.
    assert signed_in().get("/api/v1/vehicles").json() == []


def test_signed_in_users_are_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings(), "rate_per_minute", 3)
    codes = [client.get("/api/v1/auth/me").status_code for _ in range(5)]
    assert 429 in codes


def test_restore_keeps_files_inside_the_files_folder():
    from app.backup import safe

    assert safe("org/photos/a.jpg")
    for key in ("../x", "..\\..\\x", "org/..\\..\\x", "/x", "Q:x", "C:\\x", ""):
        assert not safe(key), key
