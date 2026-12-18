import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.product_availability import ProductAvailabilitySummaryRead
from app.services.product_availability_analytics import (
    get_product_availability_summary,
)


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Product Availability Intelligence"],
)


@router.get(
    "/{business_id}/availability/summary",
    response_model=ProductAvailabilitySummaryRead,
)
def read_product_availability_summary(
    business_id: uuid.UUID,
    start_date: date = Query(...),
    end_date: date = Query(...),
    product_limit: int = Query(default=50, ge=1, le=200),
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst", "viewer")
    ),
    db: Session = Depends(get_db),
):
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )

    business = db.get(Business, business_id)

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    try:
        business_zone = ZoneInfo(business.timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The business timezone configuration is invalid.",
        ) from None

    business_today = datetime.now(business_zone).date()

    if end_date > business_today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Availability summary cannot include future business dates.",
        )

    return get_product_availability_summary(
        db,
        business_id=business_id,
        start_date=start_date,
        end_date=end_date,
        product_limit=product_limit,
    )
