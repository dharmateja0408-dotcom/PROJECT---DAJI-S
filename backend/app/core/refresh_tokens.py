import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from app.core.config import settings


def generate_refresh_token() -> str:
    """Generate a cryptographically secure refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Return a SHA-256 hash of a refresh token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_refresh_expiry(
    now: datetime | None = None,
) -> datetime:
    """Calculate the maximum refresh-session expiry."""
    current_time = now or datetime.now(UTC)

    return current_time + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
