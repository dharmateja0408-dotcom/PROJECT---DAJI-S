import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.business import BusinessCreate, BusinessRead

router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Business Management"],
)


def to_business_read(
    business: Business,
    role: str,
) -> BusinessRead:
    return BusinessRead(
        id=business.id,
        name=business.name,
        business_type=business.business_type,
        timezone=business.timezone,
        membership_role=role,
        created_at=business.created_at,
    )


@router.post(
    "/",
    response_model=BusinessRead,
    status_code=status.HTTP_201_CREATED,
)
def create_business(
    payload: BusinessCreate,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    business = Business(
        name=payload.name,
        business_type=payload.business_type,
        timezone=payload.timezone,
    )

    try:
        db.add(business)
        db.flush()

        membership = BusinessMembership(
            user_id=current_user.id,
            business_id=business.id,
            role="owner",
        )

        db.add(membership)
        db.commit()
        db.refresh(business)

    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Business registration could not be completed.",
        ) from exc

    return to_business_read(business, "owner")


@router.get(
    "/",
    response_model=list[BusinessRead],
)
def list_businesses(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    statement = (
        select(Business, BusinessMembership.role)
        .join(
            BusinessMembership,
            BusinessMembership.business_id == Business.id,
        )
        .where(
            BusinessMembership.user_id == current_user.id,
            BusinessMembership.is_active.is_(True),
        )
        .order_by(Business.created_at.desc())
    )

    results = db.execute(statement).all()

    return [
        to_business_read(business, role)
        for business, role in results
    ]


@router.get(
    "/{business_id}",
    response_model=BusinessRead,
)
def get_business(
    business_id: uuid.UUID,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    statement = (
        select(Business, BusinessMembership.role)
        .join(
            BusinessMembership,
            BusinessMembership.business_id == Business.id,
        )
        .where(
            Business.id == business_id,
            BusinessMembership.user_id == current_user.id,
            BusinessMembership.is_active.is_(True),
        )
    )

    result = db.execute(statement).first()

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Business not found.",
        )

    business, role = result

    return to_business_read(business, role)
