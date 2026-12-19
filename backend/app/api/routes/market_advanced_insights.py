import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.schemas.market_advanced_insights import MarketAdvancedInsightsResponse
from app.services.market_advanced_insights import get_market_advanced_insights


router = APIRouter(prefix="/api/v1/businesses", tags=["Market Intelligence Advanced Insights"])


@router.get(
    "/{business_id}/market/analytics/advanced-insights",
    response_model=MarketAdvancedInsightsResponse,
)
def read_market_advanced_insights(
    business_id: uuid.UUID,
    window_days: int = Query(default=90, ge=7, le=365),
    stale_after_days: int = Query(default=7, ge=1, le=365),
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst", "viewer")
    ),
    db: Session = Depends(get_db),
):
    return get_market_advanced_insights(
        db,
        business_id=business_id,
        window_days=window_days,
        stale_after_days=stale_after_days,
    )
