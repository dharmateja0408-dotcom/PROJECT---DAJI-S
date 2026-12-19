import uuid
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.reports import BusinessIntelligenceReportRead
from app.services.reports import build_business_intelligence_report


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Business Reports"],
)


@router.get(
    "/{business_id}/reports/business-intelligence",
    response_model=BusinessIntelligenceReportRead,
)
def read_business_intelligence_report(
    business_id: uuid.UUID,
    lookback_days: int = Query(default=90, ge=28, le=365),
    horizon_days: int = Query(default=7, ge=1, le=28),
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst", "viewer")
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
        return build_business_intelligence_report(
            db,
            business=business,
            lookback_days=lookback_days,
            horizon_days=horizon_days,
        )
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
