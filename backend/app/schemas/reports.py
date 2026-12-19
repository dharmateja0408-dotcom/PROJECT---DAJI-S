from datetime import datetime

from pydantic import BaseModel

from app.schemas.decision_context import DecisionContextRead
from app.schemas.decision_rules import DecisionRecommendationsRead


class BusinessIntelligenceReportRead(BaseModel):
    report_version: str = "1.0"
    generated_at: datetime
    context: DecisionContextRead
    recommendations: DecisionRecommendationsRead
