from fastapi.testclient import TestClient

from app.main import app
from app.users import reset_users


def setup_function() -> None:
    reset_users()


def test_register_user_success() -> None:
    client = TestClient(app)
    response = client.post(
        "/register",
        json={"email": "alice@example.com", "password": "password123"},
    )

    assert response.status_code == 201
    assert response.json()["email"] == "alice@example.com"


def test_duplicate_email_returns_409() -> None:
    client = TestClient(app)
    payload = {"email": "alice@example.com", "password": "password123"}

    first = client.post("/register", json=payload)
    second = client.post("/register", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409
    assert "already" in second.json()["detail"].lower()
