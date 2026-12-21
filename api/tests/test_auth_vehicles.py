from fastapi.testclient import TestClient

from app.main import app


def test_requires_sign_in():
    assert TestClient(app).get("/api/v1/vehicles").status_code == 401


def test_wrong_password_and_logout(client):
    email = client.get("/api/v1/auth/me").json()["email"]
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "no"}).status_code == 401
    token = client.cookies["session"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.set("session", token)  # a stolen old cookie must be dead
    assert client.get("/api/v1/auth/me").status_code == 401


def test_vehicles(client):
    body = {"plate": "ab 123", "make": "Test", "model": "Car", "year": 2020}
    created = client.post("/api/v1/vehicles", json=body).json()
    assert created["plate"] == "AB 123"
    assert client.post("/api/v1/vehicles", json=body).status_code == 409
    assert client.post("/api/v1/vehicles", json=body | {"plate": "  "}).status_code == 422
    assert [v["id"] for v in client.get("/api/v1/vehicles").json()] == [created["id"]]
    assert client.get(f"/api/v1/vehicles/{created['id']}").json()["inspections"] == []
