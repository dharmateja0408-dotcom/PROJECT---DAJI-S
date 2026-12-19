import uuid
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.decision_rules import DecisionRecommendationsRead
from app.services.decision_context import build_decision_context
from app.services.decision_rules import generate_decision_recommendations
from app.services.decision_validation import validate_and_prioritize_recommendations
from app.services.decision_tracking import (
    get_all_decision_states,
    get_decision_states,
    merge_open_tracked_recommendations,
)


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Decision Support"],
)


@router.get(
    "/{business_id}/decisions/recommendations",
    response_model=DecisionRecommendationsRead,
)
def read_decision_recommendations(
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
        context = build_decision_context(
            db,
            business=business,
            lookback_days=lookback_days,
            forecast_horizon_days=horizon_days,
        )
        recommendations = generate_decision_recommendations(context)
        result = validate_and_prioritize_recommendations(
            context, recommendations
        )

        all_states = get_all_decision_states(db, business_id=business_id)
        states = get_decision_states(
            db,
            business_id=business_id,
            recommendation_ids=[
                item["recommendation_id"]
                for item in result["recommendations"]
            ],
        )
        for item in result["recommendations"]:
            state = states.get(item["recommendation_id"])
            if state is not None:
                item["lifecycle_status"] = state.status
                item["lifecycle_updated_at"] = state.updated_at
                item["lifecycle_note"] = state.note

        result["recommendations"] = merge_open_tracked_recommendations(
            result["recommendations"], all_states
        )
        result["recommendation_count"] = len(result["recommendations"])
        return result

    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
