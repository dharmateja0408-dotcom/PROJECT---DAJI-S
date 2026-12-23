import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.security import verify_password
from app.db.models import User
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)


def test_register_user():
    email = f"user-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    try:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Test User",
                "password": password,
            },
        )

        assert response.status_code == 201

        data = response.json()

        assert data["expires_in"] == 600
        assert data["resend_after"] == 60
        assert "password_hash" not in data
        assert "password" not in data

        with SessionLocal() as db:
            user = db.execute(
                select(User).where(User.email == email)
            ).scalar_one()

            assert user.password_hash != password
            assert verify_password(password, user.password_hash)

    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email == email))
            db.commit()


def test_duplicate_email_rejected():
    email = f"duplicate-{uuid.uuid4().hex}@example.com"
    payload = {
        "email": email,
        "full_name": "Test User",
        "password": "SecurePassword123!",
    }

    try:
        first = client.post("/api/v1/auth/register", json=payload)
        second = client.post(
            "/api/v1/auth/register",
            json={
                **payload,
                "email": email.upper(),
            },
        )

        assert first.status_code == 201
        assert second.status_code == first.status_code
        assert second.json() == first.json()

    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email == email))
            db.commit()


def test_invalid_registration_rejected():
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "not-an-email",
            "full_name": "Test User",
            "password": "short",
        },
    )

    assert response.status_code == 422
