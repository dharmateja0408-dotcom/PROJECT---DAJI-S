"""Single-use email ownership and account recovery tokens."""
import hashlib
import logging
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import urlsplit

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AuthEmailToken, User

TOKEN_LIFETIME = timedelta(minutes=30)
RESEND_INTERVAL = timedelta(seconds=60)
logger = logging.getLogger(__name__)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def send_auth_email(email: str, purpose: str, token: str) -> bool:
    base = settings.PUBLIC_APP_URL.rstrip("/")
    url = urlsplit(base)
    if (not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL
            or not url.netloc or url.scheme not in ("http", "https")
            or (url.scheme == "http" and url.hostname not in ("localhost", "127.0.0.1"))):
        return False
    path = "/verify-email" if purpose == "verify" else "/reset-password"
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = email
    message["Subject"] = "Verify your DAJIS email" if purpose == "verify" else "Reset your DAJIS password"
    message.set_content(f"Open this link within 30 minutes to continue:\n{base}{path}#token={token}\n"
                        "If you did not request this, ignore this email.")
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as server:
            if settings.SMTP_USE_TLS:
                server.starttls(context=ssl.create_default_context())
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(message)
        return True
    except (OSError, smtplib.SMTPException):
        return False


def issue_email_token(db: Session, user: User, purpose: str, *, new_registration: bool = False) -> None:
    # Serialize requests for the same account, including initial registration.
    db.execute(select(User.id).where(User.id == user.id).with_for_update()).scalar_one()
    record = db.execute(select(AuthEmailToken).where(
        AuthEmailToken.user_id == user.id, AuthEmailToken.purpose == purpose,
    )).scalar_one_or_none()
    now = datetime.now(UTC)
    if record and now - record.created_at < RESEND_INTERVAL:
        raise HTTPException(429, "Please wait before requesting another email.")
    raw = secrets.token_urlsafe(32)
    if record is None:
        record = AuthEmailToken(user_id=user.id, purpose=purpose)
        db.add(record)
    digest = token_hash(raw)
    record.token_hash = digest
    record.created_at = now
    record.expires_at = now + TOKEN_LIFETIME
    record.used_at = None
    user_id, email = user.id, user.email
    # A link must never be delivered before its token is durable.
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    try:
        delivered = send_auth_email(email, purpose, raw)
    except Exception:
        delivered = False
    if delivered:
        return

    # Invalidate only this issuance, preserving any newer concurrent token.
    try:
        locked_user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        removed = db.execute(delete(AuthEmailToken).where(
            AuthEmailToken.user_id == user_id, AuthEmailToken.purpose == purpose,
            AuthEmailToken.token_hash == digest, AuthEmailToken.used_at.is_(None),
        )).rowcount
        if new_registration and removed and locked_user and locked_user.email_verified_at is None:
            db.delete(locked_user)
        db.commit()
    except Exception:
        db.rollback()
        logger.error("Could not invalidate an undelivered email token")
    raise HTTPException(503, "Email delivery is unavailable. Please try again later.")


def consume_email_token(db: Session, raw: str, purpose: str) -> User:
    # Lock the user first, matching the issuance lock order.
    digest = token_hash(raw)
    user_id = db.execute(select(AuthEmailToken.user_id).where(
        AuthEmailToken.token_hash == digest, AuthEmailToken.purpose == purpose,
    )).scalar_one_or_none()
    if user_id is not None:
        user = db.execute(select(User).where(User.id == user_id).with_for_update()).scalar_one_or_none()
        record = db.execute(select(AuthEmailToken).where(
            AuthEmailToken.token_hash == digest, AuthEmailToken.purpose == purpose,
        ).with_for_update()).scalar_one_or_none()
        if user and user.is_active and record and record.used_at is None and record.expires_at > datetime.now(UTC):
            record.used_at = datetime.now(UTC)
            return user
    raise HTTPException(400, "This link is invalid or expired. Request a new email.")
