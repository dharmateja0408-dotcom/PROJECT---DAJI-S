import uuid
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.sales import SalesSummaryRead
from app.services.sales_analytics import get_sales_summary


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Sales Intelligence"],
)


@router.get(
    "/{business_id}/sales/summary",
    response_model=SalesSummaryRead,
)
def read_sales_summary(
    business_id: uuid.UUID,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    top_products_limit: int = Query(default=5, ge=1, le=20),
    recent_limit: int = Query(default=10, ge=1, le=50),
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner",
            "manager",
            "analyst",
            "viewer",
        )
    ),
    db: Session = Depends(get_db),
):
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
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

    # Business timezones are validated during business creation.
    # Still guard against invalid legacy database values.
    try:
        ZoneInfo(business.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The business timezone configuration is invalid.",
        ) from None

    return get_sales_summary(
        db,
        business_id=business_id,
        business_timezone=business.timezone,
        start_date=start_date,
        end_date=end_date,
        top_products_limit=top_products_limit,
        recent_limit=recent_limit,
    )
