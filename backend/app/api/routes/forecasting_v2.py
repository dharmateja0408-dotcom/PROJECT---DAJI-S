"""Upgrade 3 — Advanced AI Forecasting API Routes."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.services.advanced_forecasting import get_advanced_forecast_report

router = APIRouter(prefix="/api/v1/businesses", tags=["Advanced Forecasting"])


@router.get("/{business_id}/predictive/advanced-forecast")
def read_advanced_forecast(
    business_id: uuid.UUID,
    scope: str = Query(default="organization", pattern="^(organization|category|sku)$"),
    sku: str | None = Query(default=None),
    category: str | None = Query(default=None),
    lookback_days: int = Query(default=120, ge=14, le=365),
    horizon_days: int = Query(default=14, ge=1, le=90),
    granularity: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=404, detail="Business not found.")
    if scope == "sku" and not sku or scope == "category" and not category:
        raise HTTPException(status_code=422, detail="Select a SKU or category for this scope.")
    return get_advanced_forecast_report(
        db,
        business_id=business_id,
        business_timezone=business.timezone,
        scope=scope,
        sku=sku,
        category=category,
        lookback_days=lookback_days,
        horizon_days=horizon_days,
        granularity=granularity,
    )
