from sqlalchemy.orm import Session

from app.db.models import Business
from app.schemas.reports import BusinessIntelligenceReportRead
from app.services.decision_context import build_decision_context
from app.services.decision_rules import generate_decision_recommendations
from app.services.decision_validation import validate_and_prioritize_recommendations


def build_business_intelligence_report(
    db: Session,
    *,
    business: Business,
    lookback_days: int = 90,
    horizon_days: int = 7,
) -> dict:
    """Build a read-only report from approved DAJIS analytics services."""
    context = build_decision_context(
        db,
        business=business,
        lookback_days=lookback_days,
        forecast_horizon_days=horizon_days,
    )
    recommendation_draft = generate_decision_recommendations(context)
    validated_recommendations = validate_and_prioritize_recommendations(
        context,
        recommendation_draft,
    )
    result = {
        "report_version": "1.0",
        "generated_at": context["generated_at"],
        "context": context,
        "recommendations": validated_recommendations,
    }
    return BusinessIntelligenceReportRead.model_validate(result).model_dump(
        mode="python"
    )
