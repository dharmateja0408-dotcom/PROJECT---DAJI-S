"""Registration email codes. Only keyed digests are persisted."""
import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password, verify_password
from app.db.models import AuthEmailToken, User
from app.db.session import SessionLocal
from app.services.auth_email import deliver_message

logger = logging.getLogger(__name__)
OTP_LIFETIME = timedelta(minutes=10)
OTP_COOLDOWN = timedelta(seconds=60)
MAX_ATTEMPTS = 5
PURPOSE = "verify_otp"
INVALID_CODE = "Invalid or expired code. Request a new code if needed."
DUMMY_PASSWORD_HASH = hash_password("DAJIS-OTP-Dummy-Password-98765!")


def code_digest(user_id, code: str) -> str:
    message = f"dajis:registration-otp:{user_id}:{code}".encode()
    return hmac.new(settings.JWT_SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def send_verification_otp(email: str, code: str) -> bool:
    message = EmailMessage()
    message["To"] = email
    message["Subject"] = "Your DAJIS verification code"
    message.set_content(f"Your DAJIS verification code is {code}. It expires in 10 minutes.\n"
                        "If you did not request this, ignore this email.")
    return deliver_message(message)


def issue_verification_otp(db: Session, user: User, tasks: BackgroundTasks | None = None) -> bool:
    """Commit the code before delivery. Failed delivery still observes cooldown."""
    db.execute(select(User.id).where(User.id == user.id).with_for_update()).scalar_one()
    record = db.scalar(select(AuthEmailToken).where(
        AuthEmailToken.user_id == user.id, AuthEmailToken.purpose == PURPOSE,
    ))
    now = datetime.now(UTC)
    if record and now < record.created_at + OTP_COOLDOWN:
        db.rollback()
        return False
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = code_digest(user.id, code)
    while record and hmac.compare_digest(record.token_hash, digest):
        code = f"{secrets.randbelow(1_000_000):06d}"
        digest = code_digest(user.id, code)
    if record is None:
        record = AuthEmailToken(user_id=user.id, purpose=PURPOSE)
        db.add(record)
    record.token_hash = digest
    record.created_at = now
    record.expires_at = now + OTP_LIFETIME
    record.failed_attempts = 0
    record.used_at = None
    user_id, email = user.id, user.email
    db.commit()
    if tasks is not None:
        tasks.add_task(deliver_verification_otp, user_id, email, code, digest)
        return True
    return deliver_verification_otp(user_id, email, code, digest)


def deliver_verification_otp(user_id, email: str, code: str, digest: str) -> bool:
    try:
        delivered = send_verification_otp(email, code)
    except Exception:
        delivered = False
    if not delivered:
        # Invalidate only this issuance, retaining the cooldown and any newer code.
        with SessionLocal() as db:
            db.execute(update(AuthEmailToken).where(
                AuthEmailToken.user_id == user_id, AuthEmailToken.purpose == PURPOSE,
                AuthEmailToken.token_hash == digest, AuthEmailToken.used_at.is_(None),
            ).values(used_at=datetime.now(UTC)))
            db.commit()
        logger.warning("Registration code delivery unavailable")
    return delivered


def verify_registration_otp(db: Session, email: str, code: str, password: str) -> None:
    user = db.scalar(select(User).where(func.lower(User.email) == email).with_for_update())
    if not user or not (user.pending_email_verification or user.is_active) or user.email_verified_at is not None:
        verify_password(password, DUMMY_PASSWORD_HASH)
        raise HTTPException(400, INVALID_CODE)
    record = db.scalar(select(AuthEmailToken).where(
        AuthEmailToken.user_id == user.id, AuthEmailToken.purpose == PURPOSE,
    ).with_for_update())
    now = datetime.now(UTC)
    if not record or record.used_at is not None or record.failed_attempts >= MAX_ATTEMPTS:
        raise HTTPException(400, INVALID_CODE)
    if record.expires_at <= now:
        if hmac.compare_digest(record.token_hash, code_digest(user.id, code)):
            raise HTTPException(400, "Code expired. Request a new code.")
        raise HTTPException(400, INVALID_CODE)
    password_valid = verify_password(password, user.password_hash)
    code_valid = hmac.compare_digest(record.token_hash, code_digest(user.id, code))
    if not password_valid or not code_valid:
        record.failed_attempts += 1
        db.commit()
        raise HTTPException(400, INVALID_CODE)
    record.used_at = now
    user.email_verified_at = now
    user.pending_email_verification = False
    user.is_active = True
    db.commit()
