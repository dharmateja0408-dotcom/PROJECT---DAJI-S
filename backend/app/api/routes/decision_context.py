import uuid
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.decision_context import DecisionContextRead
from app.services.decision_context import build_decision_context


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Decision Support"],
)


@router.get(
    "/{business_id}/decisions/context",
    response_model=DecisionContextRead,
)
def read_decision_context(
    business_id: uuid.UUID,
    lookback_days: int = Query(default=90, ge=28, le=365),
    horizon_days: int = Query(default=7, ge=1, le=28),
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
        return build_decision_context(
            db,
            business=business,
            lookback_days=lookback_days,
            forecast_horizon_days=horizon_days,
        )
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
