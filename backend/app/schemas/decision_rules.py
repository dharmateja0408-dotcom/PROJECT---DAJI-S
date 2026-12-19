from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


DecisionPriority = Literal["high", "medium", "low"]

DecisionCategory = Literal[
    "inventory",
    "availability",
    "sales",
    "customer_feedback",
    "market",
]

DecisionEvidenceSource = Literal[
    "sales",
    "inventory",
    "availability",
    "predictive_readiness",
    "sentiment",
    "market",
]

DecisionEvidenceScope = Literal[
    "current_snapshot",
    "decision_period",
    "all_available_history",
    "as_of_generated_at",
]


class DecisionEvidenceRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: DecisionEvidenceSource
    metric: str = Field(min_length=1, max_length=100)
    observed_value: str = Field(min_length=1, max_length=300)
    scope: DecisionEvidenceScope
    observed_on: date | None = None
    note: str | None = Field(default=None, max_length=500)


class DecisionAffectedProductRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: str
    product_name: str
    snapshot_date: date | None = None
    quantity_on_hand: Decimal | None = None
    reorder_level: Decimal | None = None
    full_stockout_days: int | None = Field(default=None, ge=0)


class DecisionRecommendationRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recommendation_id: str = Field(min_length=1, max_length=180)
    rule_id: str = Field(min_length=1, max_length=20)

    category: DecisionCategory
    priority: DecisionPriority

    title: str = Field(min_length=1, max_length=180)
    summary: str = Field(min_length=1, max_length=1000)
    recommended_action: str = Field(min_length=1, max_length=1000)

    evidence: list[DecisionEvidenceRead] = Field(min_length=1)
    affected_products: list[DecisionAffectedProductRead] = Field(
        default_factory=list
    )
    limitations: list[str] = Field(default_factory=list)

    lifecycle_status: Literal[
        "pending", "accepted", "dismissed", "completed"
    ] = "pending"
    lifecycle_updated_at: datetime | None = None
    lifecycle_note: str | None = None


class DecisionValidationSummaryRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal[
        "passed",
        "passed_with_suppressions",
        "no_recommendations",
    ]
    input_count: int = Field(ge=0)
    validated_count: int = Field(ge=0)
    suppressed_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)


class DecisionRecommendationsDraftRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_id: UUID
    business_name: str
    generated_at: datetime

    decision_period_start: date
    decision_period_end: date

    rule_engine_version: str
    recommendation_count: int = Field(ge=0)
    recommendations: list[DecisionRecommendationRead]


class DecisionRecommendationsRead(DecisionRecommendationsDraftRead):
    validation: DecisionValidationSummaryRead
