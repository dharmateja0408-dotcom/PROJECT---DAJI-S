import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.config import settings
from app.core.refresh_tokens import (
    generate_refresh_token,
    get_refresh_expiry,
    hash_refresh_token,
)
from app.core.security import hash_password, verify_password
from app.core.tokens import create_access_token
from app.db.models import AuthRefreshToken, AuthSession, User
from app.db.session import SessionLocal, get_db
from app.schemas.auth import EmailRequest, EmailTokenRequest, PasswordResetRequest, Token, UserLogin, UserRead, UserRegister
from app.services.auth_email import consume_email_token, issue_email_token

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
)

REFRESH_COOKIE_NAME = "dajis_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"

RECOVERY_RESPONSES = {
    "/api/v1/auth/resend-verification": {"message": "If verification is required, check your email."},
    "/api/v1/auth/forgot-password": {"message": "If this account exists, check your email for recovery instructions."},
}


logger = logging.getLogger(__name__)


def process_recovery_email(email: str, purpose: str) -> None:
    """Process recovery after the response using an independent session."""
    try:
        with SessionLocal() as db:
            user = db.execute(select(User).where(
                func.lower(User.email) == email,
            ).with_for_update()).scalar_one_or_none()
            if not user or not user.is_active:
                return
            if (purpose == "verify" and user.email_verified_at is None) or (
                purpose == "reset" and user.email_verified_at is not None
            ):
                issue_email_token(db, user, purpose)
    except HTTPException as exc:
        if exc.status_code == 503:
            logger.warning("Recovery email delivery unavailable")
        elif exc.status_code != 429:
            logger.error("Recovery processing failed with status %s", exc.status_code)
    except Exception as exc:
        # Exception details can contain addresses or token values.
        logger.error("Recovery processing failed (%s)", type(exc).__name__)

# Used for a password verification attempt when an email does not exist.
DUMMY_PASSWORD_HASH = hash_password(
    "DAJIS-Dummy-Password-Not-For-Login-98765!"
)


def set_refresh_cookie(response: Response, token: str) -> None:
    """Set the refresh token in a browser-protected cookie."""
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite="lax",
    )


def clear_refresh_cookie(response: Response) -> None:
    """Remove the refresh cookie from the browser."""
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite="lax",
    )


def invalid_refresh_response() -> JSONResponse:
    """Return a generic error and clear an invalid refresh cookie."""
    response = JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "Invalid or expired refresh session."},
        headers={"WWW-Authenticate": "Bearer"},
    )
    clear_refresh_cookie(response)
    return response


def create_login_session(
    db: Session,
    user: User,
    response: Response,
) -> Token:
    """Create a database session and issue its first refresh token."""
    now = datetime.now(UTC)
    session_expiry = get_refresh_expiry(now)

    auth_session = AuthSession(
        user_id=user.id,
        expires_at=session_expiry,
    )

    db.add(auth_session)
    db.flush()

    raw_refresh_token = generate_refresh_token()

    refresh_record = AuthRefreshToken(
        session_id=auth_session.id,
        token_hash=hash_refresh_token(raw_refresh_token),
        expires_at=session_expiry,
    )

    db.add(refresh_record)
    db.commit()

    set_refresh_cookie(response, raw_refresh_token)

    access_token, expires_in = create_access_token(str(user.id), str(auth_session.id))

    return Token(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    payload: UserRegister,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().casefold()

    existing_user = db.execute(
        select(User.id).where(func.lower(User.email) == email)
    ).scalar_one_or_none()

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )

    db.add(user)

    try:
        db.flush()
        issue_email_token(db, user, "verify", new_registration=True)
        db.refresh(user)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    return user


@router.post("/verify-email")
def verify_email(payload: EmailTokenRequest, db: Session = Depends(get_db)):
    user = consume_email_token(db, payload.token, "verify")
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    db.commit()
    return {"message": "Email verified. You can now sign in."}


@router.post("/resend-verification")
def resend_verification(payload: EmailRequest, background_tasks: BackgroundTasks):
    background_tasks.add_task(process_recovery_email, str(payload.email).strip().casefold(), "verify")
    return RECOVERY_RESPONSES["/api/v1/auth/resend-verification"]


@router.post("/forgot-password")
def forgot_password(payload: EmailRequest, background_tasks: BackgroundTasks):
    background_tasks.add_task(process_recovery_email, str(payload.email).strip().casefold(), "reset")
    return RECOVERY_RESPONSES["/api/v1/auth/forgot-password"]


@router.post("/reset-password")
def reset_password(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    user = consume_email_token(db, payload.token, "reset")
    user.password_hash = hash_password(payload.password)
    db.execute(update(AuthSession).where(
        AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(UTC)))
    db.commit()
    return {"message": "Password updated. Please sign in again."}


@router.post(
    "/login",
    response_model=Token,
)
def login_user(
    payload: UserLogin,
    response: Response,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().casefold()

    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()

    stored_hash = (
        user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    )

    password_valid = verify_password(payload.password, stored_hash)

    if user is None or not password_valid or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verify your email before signing in.")

    return create_login_session(db, user, response)


@router.post(
    "/refresh",
    response_model=Token,
)
def refresh_access_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session is missing.",
        )

    token_hash = hash_refresh_token(raw_token)

    # Lock the presented token so simultaneous refresh requests
    # cannot successfully rotate the same token more than once.
    token_record = db.execute(
        select(AuthRefreshToken)
        .where(AuthRefreshToken.token_hash == token_hash)
        .with_for_update()
    ).scalar_one_or_none()

    if token_record is None:
        return invalid_refresh_response()

    auth_session = db.execute(
        select(AuthSession)
        .where(AuthSession.id == token_record.session_id)
        .with_for_update()
    ).scalar_one_or_none()

    if auth_session is None:
        return invalid_refresh_response()

    now = datetime.now(UTC)

    # Reuse of a previously rotated token revokes its entire session.
    if token_record.used_at is not None:
        if auth_session.revoked_at is None:
            auth_session.revoked_at = now
            db.commit()

        return invalid_refresh_response()

    if (
        auth_session.revoked_at is not None
        or auth_session.expires_at <= now
        or token_record.expires_at <= now
    ):
        if auth_session.revoked_at is None:
            auth_session.revoked_at = now
            db.commit()

        return invalid_refresh_response()

    user = db.get(User, auth_session.user_id)

    if user is None or not user.is_active or user.email_verified_at is None:
        auth_session.revoked_at = now
        db.commit()
        return invalid_refresh_response()

    # Mark the old token as used before storing its replacement.
    token_record.used_at = now
    auth_session.last_used_at = now

    new_raw_token = generate_refresh_token()

    new_token_record = AuthRefreshToken(
        session_id=auth_session.id,
        token_hash=hash_refresh_token(new_raw_token),
        expires_at=auth_session.expires_at,
    )

    db.add(new_token_record)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return invalid_refresh_response()

    set_refresh_cookie(response, new_raw_token)

    access_token, expires_in = create_access_token(str(user.id), str(auth_session.id))

    return Token(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout_user(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)

    if raw_token:
        token_hash = hash_refresh_token(raw_token)

        token_record = db.execute(
            select(AuthRefreshToken)
            .where(AuthRefreshToken.token_hash == token_hash)
            .with_for_update()
        ).scalar_one_or_none()

        if token_record is not None:
            auth_session = db.execute(
                select(AuthSession)
                .where(AuthSession.id == token_record.session_id)
                .with_for_update()
            ).scalar_one_or_none()

            if auth_session is not None and auth_session.revoked_at is None:
                auth_session.revoked_at = datetime.now(UTC)
                db.commit()

    clear_refresh_cookie(response)

    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get(
    "/me",
    response_model=UserRead,
)
def read_current_user(current_user: CurrentUser):
    return current_user
