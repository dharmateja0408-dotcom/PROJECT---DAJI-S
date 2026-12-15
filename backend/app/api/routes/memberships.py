import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership, User
from app.db.session import get_db
from app.schemas.membership import (
    MembershipCreate,
    MembershipRead,
    MembershipRoleUpdate,
)

router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Business Memberships"],
)


def serialize_membership(
    membership: BusinessMembership,
    user: User,
) -> MembershipRead:
    return MembershipRead(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


@router.post(
    "/{business_id}/memberships",
    response_model=MembershipRead,
    status_code=status.HTTP_201_CREATED,
)
def add_business_member(
    business_id: uuid.UUID,
    payload: MembershipCreate,
    owner: BusinessMembership = Depends(
        require_business_roles("owner")
    ),
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().casefold()

    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User account not found. The user must register first.",
        )

    existing = db.execute(
        select(BusinessMembership).where(
            BusinessMembership.business_id == business_id,
            BusinessMembership.user_id == user.id,
        )
    ).scalar_one_or_none()

    if existing is not None:
        if existing.role == "owner":
            raise HTTPException(
                status_code=409,
                detail="Owner membership cannot be changed through this endpoint.",
            )

        if existing.is_active:
            raise HTTPException(
                status_code=409,
                detail="User is already an active member.",
            )

        existing.role = payload.role
        existing.is_active = True
        membership = existing

    else:
        membership = BusinessMembership(
            business_id=business_id,
            user_id=user.id,
            role=payload.role,
            is_active=True,
        )
        db.add(membership)

    db.commit()
    db.refresh(membership)

    return serialize_membership(membership, user)


@router.get(
    "/{business_id}/memberships",
    response_model=list[MembershipRead],
)
def list_business_members(
    business_id: uuid.UUID,
    permission: BusinessMembership = Depends(
        require_business_roles("owner", "manager")
    ),
    db: Session = Depends(get_db),
):
    results = db.execute(
        select(BusinessMembership, User)
        .join(User, User.id == BusinessMembership.user_id)
        .where(
            BusinessMembership.business_id == business_id
        )
        .order_by(BusinessMembership.created_at.asc())
    ).all()

    return [
        serialize_membership(membership, user)
        for membership, user in results
    ]


@router.patch(
    "/{business_id}/memberships/{membership_id}/role",
    response_model=MembershipRead,
)
def update_member_role(
    business_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: MembershipRoleUpdate,
    owner: BusinessMembership = Depends(
        require_business_roles("owner")
    ),
    db: Session = Depends(get_db),
):
    membership = db.execute(
        select(BusinessMembership).where(
            BusinessMembership.id == membership_id,
            BusinessMembership.business_id == business_id,
        )
    ).scalar_one_or_none()

    if membership is None:
        raise HTTPException(
            status_code=404,
            detail="Membership not found.",
        )

    if membership.role == "owner":
        raise HTTPException(
            status_code=409,
            detail="Owner role cannot be changed through this endpoint.",
        )

    user = db.get(User, membership.user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found.",
        )

    membership.role = payload.role

    db.commit()
    db.refresh(membership)

    return serialize_membership(membership, user)


@router.delete(
    "/{business_id}/memberships/{membership_id}",
    response_model=MembershipRead,
)
def deactivate_business_member(
    business_id: uuid.UUID,
    membership_id: uuid.UUID,
    owner: BusinessMembership = Depends(
        require_business_roles("owner")
    ),
    db: Session = Depends(get_db),
):
    membership = db.execute(
        select(BusinessMembership).where(
            BusinessMembership.id == membership_id,
            BusinessMembership.business_id == business_id,
        )
    ).scalar_one_or_none()

    if membership is None:
        raise HTTPException(
            status_code=404,
            detail="Membership not found.",
        )

    if membership.role == "owner":
        raise HTTPException(
            status_code=409,
            detail="Owner membership cannot be deactivated through this endpoint.",
        )

    user = db.get(User, membership.user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="User not found.",
        )

    membership.is_active = False

    db.commit()
    db.refresh(membership)

    return serialize_membership(membership, user)
