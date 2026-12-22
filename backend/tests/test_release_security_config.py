import ssl
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.services.auth_email import send_auth_email


def make_settings(**overrides):
    return Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg://test/test",
        JWT_SECRET_KEY="x" * 64,
        **overrides,
    )


def test_production_requires_https_and_secure_cookies():
    config = make_settings(APP_ENV="production", PUBLIC_APP_URL="https://example.com",
                           REFRESH_COOKIE_SECURE=True)
    assert config.REFRESH_COOKIE_SECURE
    with pytest.raises(ValidationError, match="REFRESH_COOKIE_SECURE"):
        make_settings(APP_ENV="production", PUBLIC_APP_URL="https://example.com",
                      REFRESH_COOKIE_SECURE=False)
    with pytest.raises(ValidationError, match="HTTPS"):
        make_settings(APP_ENV="production", PUBLIC_APP_URL="http://example.com",
                      REFRESH_COOKIE_SECURE=True)


def test_local_http_development_allows_insecure_cookie():
    config = make_settings(APP_ENV="development", PUBLIC_APP_URL="http://localhost:5173",
                           REFRESH_COOKIE_SECURE=False)
    assert not config.REFRESH_COOKIE_SECURE


def test_insecure_cookie_cannot_be_used_with_remote_url():
    with pytest.raises(ValidationError, match="local HTTP"):
        make_settings(APP_ENV="development", PUBLIC_APP_URL="https://example.com",
                      REFRESH_COOKIE_SECURE=False)


def test_production_smtp_requires_verified_tls():
    with pytest.raises(ValidationError, match="SMTP_USE_TLS"):
        make_settings(APP_ENV="production", PUBLIC_APP_URL="https://example.com",
                      REFRESH_COOKIE_SECURE=True, SMTP_HOST="smtp.example.com", SMTP_USE_TLS=False)
    config = make_settings(APP_ENV="development", PUBLIC_APP_URL="http://localhost:5173",
                           REFRESH_COOKIE_SECURE=False, SMTP_HOST="localhost", SMTP_USE_TLS=False)
    assert not config.SMTP_USE_TLS


def test_auth_email_starttls_verifies_certificate_and_hostname(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "noreply@example.com")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr(settings, "PUBLIC_APP_URL", "http://localhost:5173")
    smtp = MagicMock()
    monkeypatch.setattr("app.services.auth_email.smtplib.SMTP", smtp)
    assert send_auth_email("user@example.com", "verify", "test-token")
    server = smtp.return_value.__enter__.return_value
    context = server.starttls.call_args.kwargs["context"]
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    server.send_message.assert_called_once()
