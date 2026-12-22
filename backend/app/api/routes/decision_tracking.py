import uuid
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.decision_tracking import (
    DecisionStatusHistoryRead,
    DecisionStatusUpdate,
    DecisionTrackingRead,
)
from app.services.decision_context import build_decision_context
from app.services.decision_rules import generate_decision_recommendations
from app.services.decision_validation import (
    validate_and_prioritize_recommendations,
)
from app.services.decision_tracking import (
    InvalidDecisionStatusTransition,
    get_decision_history,
    get_decision_state,
    update_decision_status,
)


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Decision Tracking"],
)


def _current_recommendation(
    db: Session,
    business: Business,
    recommendation_id: str,
    *,
    lookback_days: int = 90,
    horizon_days: int = 7,
):
    context = build_decision_context(
        db,
        business=business,
        lookback_days=lookback_days,
        forecast_horizon_days=horizon_days,
    )
    draft = generate_decision_recommendations(context)
    validated = validate_and_prioritize_recommendations(context, draft)

    for item in validated["recommendations"]:
        if item["recommendation_id"] == recommendation_id:
            return item

    return None


@router.post(
    "/{business_id}/decisions/recommendations/{recommendation_id}/status",
    response_model=DecisionTrackingRead,
)
def set_recommendation_status(
    business_id: uuid.UUID,
    recommendation_id: str,
    payload: DecisionStatusUpdate,
    current_user: CurrentUser,
    lookback_days: int = Query(default=90, ge=28, le=365),
    horizon_days: int = Query(default=7, ge=1, le=28),
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst")
    ),
    db: Session = Depends(get_db),
):
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    existing_state = get_decision_state(
        db, business_id=business_id, recommendation_id=recommendation_id
    )
    recommendation = (
        existing_state.recommendation_snapshot if existing_state else None
    )
    if recommendation is None:
        try:
            recommendation = _current_recommendation(
                db, business, recommendation_id,
                lookback_days=lookback_days, horizon_days=horizon_days,
            )
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

    # Older rows may predate snapshots; their persisted state still allows
    # completion/reopening even when the originating rule no longer fires.
    if recommendation is None and existing_state is not None:
        recommendation = {"rule_id": existing_state.rule_id}
    if recommendation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Current validated recommendation not found.",
        )

    required_snapshot_fields = (
        "recommendation_id", "rule_id", "category", "priority", "title",
        "summary", "recommended_action", "evidence", "affected_products",
        "limitations",
    )
    snapshot = (
        jsonable_encoder(recommendation)
        if all(key in recommendation for key in required_snapshot_fields)
        else None
    )

    try:
        state = update_decision_status(
            db,
            business_id=business_id,
            recommendation_id=recommendation_id,
            rule_id=recommendation["rule_id"],
            new_status=payload.status,
            actor_user_id=current_user.id,
            note=payload.note,
            recommendation_snapshot=snapshot,
        )
    except InvalidDecisionStatusTransition as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return {
        "business_id": state.business_id,
        "recommendation_id": state.recommendation_id,
        "rule_id": state.rule_id,
        "status": state.status,
        "note": state.note,
        "updated_at": state.updated_at,
    }


@router.get(
    "/{business_id}/decisions/recommendations/{recommendation_id}/history",
    response_model=DecisionStatusHistoryRead,
)
def read_recommendation_history(
    business_id: uuid.UUID,
    recommendation_id: str,
    lookback_days: int = Query(default=90, ge=28, le=365),
    horizon_days: int = Query(default=7, ge=1, le=28),
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner", "manager", "analyst", "viewer"
        )
    ),
    db: Session = Depends(get_db),
):
    result = get_decision_history(
        db,
        business_id=business_id,
        recommendation_id=recommendation_id,
    )

    if result is None:
        business = db.get(Business, business_id)
        if business and _current_recommendation(
            db, business, recommendation_id, lookback_days=lookback_days, horizon_days=horizon_days,
        ):
            return {"business_id": business_id, "recommendation_id": recommendation_id,
                    "current_status": "pending", "events": []}
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation history not found.",
        )

    state, events = result

    return {
        "business_id": business_id,
        "recommendation_id": recommendation_id,
        "current_status": state.status,
        "events": events,
    }
