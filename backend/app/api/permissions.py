import uuid
from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.models import BusinessMembership
from app.db.session import get_db


def require_business_roles(
    *allowed_roles: str,
) -> Callable:
    """
    Require an active membership in a business and one of
    the specified roles.
    """

    def check_permission(
        business_id: uuid.UUID,
        current_user: CurrentUser,
        db: Session = Depends(get_db),
    ) -> BusinessMembership:

        membership = db.execute(
            select(BusinessMembership).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.user_id == current_user.id,
                BusinessMembership.is_active.is_(True),
            )
        ).scalar_one_or_none()

        # Conceal businesses the user does not belong to.
        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Business not found.",
            )

        if membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )

        return membership

    return check_permission
