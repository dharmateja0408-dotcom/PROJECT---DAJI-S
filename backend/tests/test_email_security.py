import asyncio
import uuid
import ssl
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.db.models import AuthEmailToken, User
from app.db.session import SessionLocal
from app.main import app
from app.services.email_otp import send_verification_otp
from app.services.auth_email import configured_sender
from conftest import OUTBOX

client = TestClient(app)


def test_email_ownership_recovery_and_revocation(monkeypatch):
    email = f"ownership-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"
    payload = {"email": email, "full_name": "Ownership Test", "password": password}
    try:
        assert client.post("/api/v1/auth/register", json=payload).status_code == 201
        token = OUTBOX[email, "verify"]
        assert client.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code == 403
        resend = client.post("/api/v1/auth/resend-verification", json={"email": email})
        assert resend.status_code == 200
        assert resend.json() == {"message": "If verification is required, check your email."}
        with SessionLocal() as db:
            record = db.execute(select(AuthEmailToken).join(User).where(User.email == email)).scalar_one()
            assert record.token_hash != token
        assert client.post("/api/v1/auth/verify-otp", json={"email": email, "code": token, "password": password}).status_code == 200
        assert client.post("/api/v1/auth/verify-otp", json={"email": email, "code": token, "password": password}).status_code == 400
        login = client.post("/api/v1/auth/login", json={"email": email.upper(), "password": password})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
        reset = OUTBOX[email, "reset"]
        assert client.post("/api/v1/auth/reset-password", json={"token": reset, "password": "NewSecurePassword123!"}).status_code == 200
        assert client.post("/api/v1/auth/reset-password", json={"token": reset, "password": "NewSecurePassword123!"}).status_code == 400
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "NewSecurePassword123!"}).status_code == 200
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email == email))
            db.commit()


def test_delivery_failure_and_expired_token(monkeypatch):
    email = f"expired-{uuid.uuid4().hex}@example.com"
    payload = {"email": email, "full_name": "Expired Test", "password": "SecurePassword123!"}
    try:
        monkeypatch.setattr("app.services.email_otp.send_verification_otp", lambda *args: False)
        assert client.post("/api/v1/auth/register", json=payload).status_code == 201
        with SessionLocal() as db:
            user_id = db.scalar(select(User.id).where(User.email == email))
            assert user_id is not None
            record = db.scalar(select(AuthEmailToken).where(AuthEmailToken.user_id == user_id))
            assert record.used_at is not None
            record.created_at = datetime.now(UTC) - timedelta(minutes=2)
            db.commit()
        monkeypatch.undo()
        def deliver(address, purpose, token):
            OUTBOX[address, purpose] = token
            return True
        monkeypatch.setattr("app.services.auth_email.send_auth_email", deliver)
        monkeypatch.setattr("app.services.email_otp.send_verification_otp",
                            lambda address, code: deliver(address, "verify", code))
        assert client.post("/api/v1/auth/resend-verification", json={"email": email}).status_code == 200
        token = OUTBOX[email, "verify"]
        with SessionLocal() as db:
            user_id = select(User.id).where(User.email == email)
            db.execute(update(AuthEmailToken).where(AuthEmailToken.user_id.in_(user_id))
                       .values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
            db.commit()
        assert client.post("/api/v1/auth/verify-otp", json={
            "email": email, "code": token, "password": payload["password"],
        }).status_code == 400
        assert client.post("/api/v1/auth/login", json={"email": email, "password": payload["password"]}).status_code == 403
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email == email))
            db.commit()


@pytest.fixture
def recovery_accounts():
    unverified = f"unverified-{uuid.uuid4().hex}@example.com"
    verified = f"verified-{uuid.uuid4().hex}@example.com"
    missing = f"missing-{uuid.uuid4().hex}@example.com"
    try:
        for email in (unverified, verified):
            response = client.post("/api/v1/auth/register", json={
                "email": email, "full_name": "Recovery Test", "password": "SecurePassword123!",
            })
            assert response.status_code == 201
        assert client.post("/api/v1/auth/verify-otp", json={
            "email": verified, "code": OUTBOX[verified, "verify"], "password": "SecurePassword123!",
        }).status_code == 200
        yield unverified, verified, missing
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.email.in_((unverified, verified))))
            db.commit()


def recovery_response(endpoint, email):
    response = client.post(f"/api/v1/auth/{endpoint}", json={"email": email})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(("endpoint", "purpose"), [
    ("resend-verification", "verify"), ("forgot-password", "reset"),
])
def test_recovery_processing_runs_after_response(endpoint, purpose, monkeypatch):
    import httpx

    events = []
    monkeypatch.setattr("app.api.routes.auth.process_recovery_email",
                        lambda email, task_purpose: events.append((email, task_purpose)))

    async def observed_app(scope, receive, send):
        async def observed_send(message):
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                events.append("response sent")

        await app(scope, receive, observed_send)

    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=observed_app),
                                     base_url="http://test") as http:
            return await http.post(f"/api/v1/auth/{endpoint}", json={"email": "USER@example.com"})

    response = asyncio.run(request())
    assert response.status_code == 200
    assert events == ["response sent", ("user@example.com", purpose)]


def test_verification_resend_issues_usable_single_use_token(recovery_accounts):
    unverified, _, _ = recovery_accounts
    original = OUTBOX[unverified, "verify"]
    with SessionLocal() as db:
        user_id = select(User.id).where(User.email == unverified)
        db.execute(update(AuthEmailToken).where(AuthEmailToken.user_id.in_(user_id))
                   .values(created_at=datetime.now(UTC) - timedelta(minutes=2)))
        db.commit()
    recovery_response("resend-verification", unverified)
    token = OUTBOX[unverified, "verify"]
    assert token != original
    assert client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": original, "password": "SecurePassword123!"}).status_code == 400
    assert client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": token, "password": "SecurePassword123!"}).status_code == 200
    assert client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": token, "password": "SecurePassword123!"}).status_code == 400


def test_recovery_responses_do_not_reveal_account_or_verification_status(recovery_accounts):
    for endpoint in ("resend-verification", "forgot-password"):
        responses = [recovery_response(endpoint, email) for email in recovery_accounts]
        assert responses[0] == responses[1] == responses[2]


def test_recovery_cooldowns_remain_effective(recovery_accounts, monkeypatch):
    unverified, verified, missing = recovery_accounts
    deliveries = []
    monkeypatch.setattr("app.services.auth_email.send_auth_email",
                        lambda email, purpose, token: deliveries.append((email, purpose, token)) or True)

    # Registration already issued the verification token.
    original = OUTBOX[unverified, "verify"]
    assert recovery_response("resend-verification", unverified) == recovery_response("resend-verification", missing)
    assert deliveries == []
    assert client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": original, "password": "SecurePassword123!"}).status_code == 200

    recovery_response("forgot-password", verified)
    assert len(deliveries) == 1
    reset_token = deliveries[0][2]
    assert recovery_response("forgot-password", verified) == recovery_response("forgot-password", missing)
    assert len(deliveries) == 1
    assert client.post("/api/v1/auth/reset-password", json={
        "token": reset_token, "password": "NewSecurePassword123!",
    }).status_code == 200


def test_smtp_failure_is_generic_for_recovery(recovery_accounts, monkeypatch):
    unverified, verified, missing = recovery_accounts
    # Allow the verification resend to reach the mocked delivery failure.
    with SessionLocal() as db:
        user_id = select(User.id).where(User.email == unverified)
        db.execute(update(AuthEmailToken).where(AuthEmailToken.user_id.in_(user_id))
                   .values(created_at=datetime.now(UTC) - timedelta(minutes=2)))
        db.commit()
    attempts = []
    monkeypatch.setattr("app.services.auth_email.send_auth_email",
                        lambda email, purpose, token: attempts.append((email, purpose)) or False)
    monkeypatch.setattr("app.services.email_otp.send_verification_otp",
                        lambda email, code: attempts.append((email, "verify")) or False)
    for endpoint in ("resend-verification", "forgot-password"):
        responses = [recovery_response(endpoint, email) for email in recovery_accounts]
        assert responses[0] == responses[1] == responses[2]
    assert attempts == [(unverified, "verify"), (verified, "reset")]


def test_recovery_ip_limits_return_generic_success(recovery_accounts, monkeypatch):
    from app.core.config import settings

    unverified, verified, missing = recovery_accounts
    monkeypatch.setattr(settings, "API_RATE_LIMIT_PER_MINUTE", 20)
    monkeypatch.setattr("app.services.auth_email.send_auth_email",
                        lambda *args: pytest.fail("IP-limited requests must not send email"))
    # The fixture used three auth requests. Reach the auth-specific IP limit.
    for _ in range(12):
        recovery_response("resend-verification", missing)
    assert recovery_response("forgot-password", verified) == recovery_response("forgot-password", missing)
    assert client.post("/api/v1/auth/login", json={
        "email": verified, "password": "SecurePassword123!",
    }).status_code == 429
    for _ in range(25):
        recovery_response("resend-verification", missing)
    for endpoint in ("resend-verification", "forgot-password"):
        responses = [recovery_response(endpoint, email) for email in (unverified, verified, missing)]
        assert responses[0] == responses[1] == responses[2]


def test_otp_locks_after_five_wrong_codes_and_does_not_echo_code(recovery_accounts):
    unverified, _, _ = recovery_accounts
    code = OUTBOX[unverified, "verify"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        response = client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": wrong, "password": "SecurePassword123!"})
        assert response.status_code == 400
        assert wrong not in response.text
    assert client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": code, "password": "SecurePassword123!"}).status_code == 400
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.email == unverified))
        record = db.scalar(select(AuthEmailToken).where(
            AuthEmailToken.user_id == user_id, AuthEmailToken.purpose == "verify_otp",
        ))
        assert record.failed_attempts == 5


def test_otp_verification_rate_limited(recovery_accounts):
    unverified, _, _ = recovery_accounts
    for _ in range(15):
        response = client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": "invalid"})
        if response.status_code == 429:
            break
    else:
        response = client.post("/api/v1/auth/verify-otp", json={"email": unverified, "code": "invalid"})
    assert response.status_code == 429


def test_gmail_otp_uses_verified_starttls(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr(settings, "EMAIL_FROM", "sender@example.com")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "sender@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-only")
    smtp = MagicMock()
    monkeypatch.setattr("app.services.auth_email.smtplib.SMTP", smtp)
    assert send_verification_otp("recipient@example.com", "012345")
    server = smtp.return_value.__enter__.return_value
    context = server.starttls.call_args.kwargs["context"]
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    message = server.send_message.call_args.args[0]
    assert "012345" in message.get_content()
    assert message["From"] == "sender@example.com"


def test_pending_registration_cannot_activate_another_password(recovery_accounts):
    email, _, _ = recovery_accounts
    old_code = OUTBOX[email, "verify"]
    replacement = "DifferentSecurePassword123!"
    # A repeated registration during cooldown cannot change the pending password.
    response = client.post("/api/v1/auth/register", json={
        "email": email, "full_name": "Another User", "password": replacement,
    })
    assert response.status_code == 201
    assert client.post("/api/v1/auth/verify-otp", json={
        "email": email, "code": old_code, "password": replacement,
    }).status_code == 400
    with SessionLocal() as db:
        user_id = select(User.id).where(User.email == email)
        db.execute(update(AuthEmailToken).where(
            AuthEmailToken.user_id.in_(user_id), AuthEmailToken.purpose == "verify_otp",
        ).values(created_at=datetime.now(UTC) - timedelta(minutes=2)))
        db.commit()
    client.post("/api/v1/auth/register", json={
        "email": email, "full_name": "Another User", "password": replacement,
    })
    new_code = OUTBOX[email, "verify"]
    assert new_code != old_code
    assert client.post("/api/v1/auth/verify-otp", json={
        "email": email, "code": old_code, "password": "SecurePassword123!",
    }).status_code == 400
    assert client.post("/api/v1/auth/verify-otp", json={
        "email": email, "code": new_code, "password": replacement,
    }).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": email, "password": replacement}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "SecurePassword123!"}).status_code == 401


def test_placeholder_email_from_falls_back_to_legacy_sender(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "EMAIL_FROM", "your-gmail-address@gmail.com")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "legacy-owner@gmail.com")
    assert configured_sender() == "legacy-owner@gmail.com"


def test_placeholder_senders_are_not_accepted(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "EMAIL_FROM", "your-gmail-address@gmail.com")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "replace-with-email")
    assert configured_sender() is None
