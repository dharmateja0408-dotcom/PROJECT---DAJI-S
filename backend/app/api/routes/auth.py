from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.security import hash_password, verify_password
from app.core.tokens import create_access_token
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import Token, UserLogin, UserRead, UserRegister

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
)

# Used for a password verification attempt when an email does not exist.
# This reduces timing differences that could reveal registered email addresses.
DUMMY_PASSWORD_HASH = hash_password(
    "DAJIS-Dummy-Password-Not-For-Login-98765!"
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
        db.commit()
        db.refresh(user)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    return user


@router.post(
    "/login",
    response_model=Token,
)
def login_user(
    payload: UserLogin,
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

    access_token, expires_in = create_access_token(str(user.id))

    return Token(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.get(
    "/me",
    response_model=UserRead,
)
def read_current_user(current_user: CurrentUser):
    return current_user
