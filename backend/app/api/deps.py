import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.tokens import decode_access_token
from app.db.models import AuthSession, User
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


def valid_access_session(db: Session, payload: dict, user_id: uuid.UUID) -> bool:
    try:
        session_id = uuid.UUID(payload["sid"])
    except (KeyError, ValueError, TypeError):
        return False
    session = db.get(AuthSession, session_id)
    return bool(session and session.user_id == user_id and session.revoked_at is None
                and session.expires_at > datetime.now(UTC))


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    try:
        payload = decode_access_token(credentials.credentials)

        if payload.get("type") != "access":
            raise unauthorized

        user_id = uuid.UUID(payload["sub"])

    except (InvalidTokenError, ValueError, KeyError, TypeError):
        raise unauthorized

    user = db.get(User, user_id)

    if (user is None or not user.is_active or user.email_verified_at is None
            or not valid_access_session(db, payload, user_id)):
        raise unauthorized

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
