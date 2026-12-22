from conftest import register_verified
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.refresh_tokens import hash_refresh_token
from app.db.models import AuthRefreshToken, AuthSession, User
from app.db.session import SessionLocal
from app.main import app

REFRESH_COOKIE_NAME = "dajis_refresh"
TEST_PASSWORD = "SecurePassword123!"


def create_user(client: TestClient) -> tuple[str, str]:
    email = f"session-{uuid.uuid4().hex}@example.com"

    response = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Session Test User",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 201
    return email, response.json()["id"]


def cleanup_user(user_id: str) -> None:
    with SessionLocal() as db:
        db.execute(
            delete(User).where(User.id == uuid.UUID(user_id))
        )
        db.commit()


def login(client: TestClient, email: str):
    return client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": TEST_PASSWORD,
        },
    )


def test_login_sets_securely_configured_refresh_cookie():
    with TestClient(app) as client:
        email, user_id = create_user(client)

        try:
            response = login(client, email)

            assert response.status_code == 200
            assert response.json()["token_type"] == "bearer"

            refresh_token = response.cookies.get(REFRESH_COOKIE_NAME)
            assert refresh_token is not None

            cookie_header = response.headers.get("set-cookie", "").lower()

            assert "httponly" in cookie_header
            assert "samesite=lax" in cookie_header
            assert "path=/api/v1/auth" in cookie_header

            # The raw refresh token must not be returned in the JSON body.
            assert refresh_token not in response.text

            with SessionLocal() as db:
                token_record = db.execute(
                    select(AuthRefreshToken).where(
                        AuthRefreshToken.token_hash
                        == hash_refresh_token(refresh_token)
                    )
                ).scalar_one()

                assert token_record.used_at is None

                auth_session = db.get(
                    AuthSession,
                    token_record.session_id,
                )

                assert auth_session is not None
                assert auth_session.user_id == uuid.UUID(user_id)
                assert auth_session.revoked_at is None

        finally:
            cleanup_user(user_id)


def test_refresh_rotates_token_and_reuse_revokes_session():
    with TestClient(app) as client:
        email, user_id = create_user(client)

        try:
            login_response = login(client, email)
            assert login_response.status_code == 200

            old_token = login_response.cookies.get(REFRESH_COOKIE_NAME)
            assert old_token is not None

            refresh_response = client.post("/api/v1/auth/refresh")

            assert refresh_response.status_code == 200
            assert refresh_response.json()["token_type"] == "bearer"

            new_token = refresh_response.cookies.get(REFRESH_COOKIE_NAME)

            assert new_token is not None
            assert new_token != old_token

            # Reusing the old token must revoke the entire session.
            reuse_response = client.post(
                "/api/v1/auth/refresh",
                cookies={REFRESH_COOKIE_NAME: old_token},
            )

            assert reuse_response.status_code == 401

            # The newly issued token must also fail because its session
            # was revoked after detecting reuse of the old token.
            revoked_response = client.post(
                "/api/v1/auth/refresh",
                cookies={REFRESH_COOKIE_NAME: new_token},
            )

            assert revoked_response.status_code == 401

            with SessionLocal() as db:
                old_record = db.execute(
                    select(AuthRefreshToken).where(
                        AuthRefreshToken.token_hash
                        == hash_refresh_token(old_token)
                    )
                ).scalar_one()

                assert old_record.used_at is not None

                auth_session = db.get(
                    AuthSession,
                    old_record.session_id,
                )

                assert auth_session is not None
                assert auth_session.revoked_at is not None

        finally:
            cleanup_user(user_id)


def test_logout_revokes_refresh_session():
    with TestClient(app) as client:
        email, user_id = create_user(client)

        try:
            login_response = login(client, email)
            assert login_response.status_code == 200

            refresh_token = login_response.cookies.get(REFRESH_COOKIE_NAME)
            assert refresh_token is not None

            logout_response = client.post("/api/v1/auth/logout")

            assert logout_response.status_code == 204

            cookie_header = logout_response.headers.get(
                "set-cookie", ""
            ).lower()

            assert "max-age=0" in cookie_header

            with SessionLocal() as db:
                token_record = db.execute(
                    select(AuthRefreshToken).where(
                        AuthRefreshToken.token_hash
                        == hash_refresh_token(refresh_token)
                    )
                ).scalar_one()

                auth_session = db.get(
                    AuthSession,
                    token_record.session_id,
                )

                assert auth_session is not None
                assert auth_session.revoked_at is not None

            # Even presenting the previous cookie cannot restore the session.
            refresh_response = client.post(
                "/api/v1/auth/refresh",
                cookies={REFRESH_COOKIE_NAME: refresh_token},
            )

            assert refresh_response.status_code == 401

        finally:
            cleanup_user(user_id)


def test_refresh_rejects_missing_cookie():
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/refresh")

        assert response.status_code == 401


def test_logout_without_cookie_succeeds():
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/logout")

        assert response.status_code == 204
