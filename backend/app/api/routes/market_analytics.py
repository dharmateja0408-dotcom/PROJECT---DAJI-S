import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.schemas.market_analytics import (
    MarketPriceComparisonResponse,
    MarketPriceHistoryResponse,
    MarketPromotionsResponse,
)
from app.services.market_analytics import (
    MarketAnalyticsResourceNotFound,
    get_market_price_comparison,
    get_market_price_history,
    list_market_promotions,
)


router = APIRouter(prefix="/api/v1/businesses", tags=["Market Intelligence Analytics"])


def _validate_range(observed_from: datetime | None, observed_to: datetime | None) -> None:
    if observed_from is not None and (observed_from.tzinfo is None or observed_from.utcoffset() is None):
        raise HTTPException(status_code=422, detail="observed_from must include a timezone offset.")
    if observed_to is not None and (observed_to.tzinfo is None or observed_to.utcoffset() is None):
        raise HTTPException(status_code=422, detail="observed_to must include a timezone offset.")
    if observed_from is not None and observed_to is not None and observed_from > observed_to:
        raise HTTPException(status_code=422, detail="observed_from must be on or before observed_to.")


@router.get(
    "/{business_id}/market/analytics/price-comparison",
    response_model=MarketPriceComparisonResponse,
)
def read_market_price_comparison(
    business_id: uuid.UUID,
    sku: str | None = Query(default=None, min_length=1, max_length=100),
    stale_after_days: int = Query(default=7, ge=1, le=365),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return get_market_price_comparison(
        db,
        business_id=business_id,
        sku=sku,
        stale_after_days=stale_after_days,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{business_id}/market/analytics/price-history",
    response_model=MarketPriceHistoryResponse,
)
def read_market_price_history(
    business_id: uuid.UUID,
    mapping_id: uuid.UUID,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    _validate_range(observed_from, observed_to)
    try:
        return get_market_price_history(
            db,
            business_id=business_id,
            mapping_id=mapping_id,
            observed_from=observed_from,
            observed_to=observed_to,
            limit=limit,
        )
    except MarketAnalyticsResourceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/{business_id}/market/analytics/promotions",
    response_model=MarketPromotionsResponse,
)
def read_market_promotions(
    business_id: uuid.UUID,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    _validate_range(observed_from, observed_to)
    return list_market_promotions(
        db,
        business_id=business_id,
        observed_from=observed_from,
        observed_to=observed_to,
        limit=limit,
        offset=offset,
    )
