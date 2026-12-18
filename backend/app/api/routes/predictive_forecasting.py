import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.predictive_forecast import PredictiveForecastRead
from app.services.predictive_forecasting import get_predictive_forecast


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Predictive Intelligence"],
)


@router.get(
    "/{business_id}/predictive/forecast",
    response_model=PredictiveForecastRead,
)
def read_predictive_forecast(
    business_id: uuid.UUID,
    lookback_days: int = Query(default=90, ge=28, le=365),
    horizon_days: int = Query(default=7, ge=1, le=28),
    product_limit: int = Query(default=20, ge=1, le=50),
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
        return get_predictive_forecast(
            db,
            business_id=business_id,
            business_timezone=business.timezone,
            lookback_days=lookback_days,
            horizon_days=horizon_days,
            product_limit=product_limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
