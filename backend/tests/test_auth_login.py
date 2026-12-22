from conftest import register_verified
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)

TEST_PASSWORD = "SecurePassword123!"


def create_test_user():
    email = f"login-{uuid.uuid4().hex}@example.com"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Login Test User",
            "password": TEST_PASSWORD,
        },
    )

    assert registration.status_code == 201

    return email, registration.json()["id"]


def delete_test_user(user_id: str):
    with SessionLocal() as db:
        db.execute(delete(User).where(User.id == user_id))
        db.commit()


def test_login_and_current_user():
    email, user_id = create_test_user()

    try:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": email,
                "password": TEST_PASSWORD,
            },
        )

        assert response.status_code == 200

        token_data = response.json()
        assert token_data["token_type"] == "bearer"
        assert token_data["expires_in"] == 1200

        token = token_data["access_token"]

        me_response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert me_response.status_code == 200
        assert me_response.json()["email"] == email
        assert me_response.json()["id"] == user_id
        assert "password_hash" not in me_response.json()

    finally:
        delete_test_user(user_id)


def test_login_rejects_wrong_password():
    email, user_id = create_test_user()

    try:
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": email,
                "password": "WrongPassword123!",
            },
        )

        assert response.status_code == 401

    finally:
        delete_test_user(user_id)


def test_current_user_requires_token():
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_current_user_rejects_invalid_token():
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401


def test_inactive_user_cannot_login():
    email, user_id = create_test_user()

    try:
        with SessionLocal() as db:
            user = db.get(User, uuid.UUID(user_id))
            assert user is not None
            user.is_active = False
            db.commit()

        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": email,
                "password": TEST_PASSWORD,
            },
        )

        assert response.status_code == 401

    finally:
        delete_test_user(user_id)


def test_current_user_rejects_expired_access_token():
    from datetime import UTC, datetime, timedelta

    import jwt

    from app.core.config import settings

    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
            "type": "access",
            "jti": str(uuid.uuid4()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
