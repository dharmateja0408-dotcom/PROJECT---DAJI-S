import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.predictive import PredictiveReadinessRead
from app.services.predictive_readiness import get_predictive_readiness


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Predictive Intelligence"],
)


@router.get(
    "/{business_id}/predictive/readiness",
    response_model=PredictiveReadinessRead,
)
def read_predictive_readiness(
    business_id: uuid.UUID,
    lookback_days: int = Query(default=90, ge=7, le=365),
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner", "manager", "analyst", "viewer"
        )
    ),
    db: Session = Depends(get_db),
):
    business = db.get(Business, business_id)

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    try:
        ZoneInfo(business.timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The business timezone configuration is invalid.",
        ) from None

    return get_predictive_readiness(
        db,
        business_id=business_id,
        business_timezone=business.timezone,
        lookback_days=lookback_days,
    )
