import pytest
import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

# Refuse collection unless the caller explicitly selected the isolated database.
if not os.environ.get("DATABASE_URL") or make_url(os.environ["DATABASE_URL"]).database != "dajis_v2_test":
    raise RuntimeError("Tests require an explicit DATABASE_URL for dajis_v2_test.")

from app.main import reset_rate_limits

OUTBOX = {}


@pytest.fixture(scope="session", autouse=True)
def verify_test_database():
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        with engine.connect() as connection:
            assert connection.execute(text("select current_database()")).scalar_one() == "dajis_v2_test"
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def mock_auth_delivery(monkeypatch):
    OUTBOX.clear()

    def deliver(email, purpose, token):
        OUTBOX[email, purpose] = token
        return True

    monkeypatch.setattr("app.services.auth_email.send_auth_email", deliver)
    yield
    OUTBOX.clear()


def register_verified(client, *args, **kwargs):
    response = client.post(*args, **kwargs)
    if response.status_code == 201:
        email = response.json()["email"]
        verified = client.post("/api/v1/auth/verify-email", json={"token": OUTBOX[email, "verify"]})
        assert verified.status_code == 200
    return response


@pytest.fixture(autouse=True)
def _clear_api_rate_limits_between_tests():
    reset_rate_limits()
    yield
    reset_rate_limits()
