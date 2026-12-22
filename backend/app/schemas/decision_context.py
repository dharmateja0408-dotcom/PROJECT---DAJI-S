from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.customer_intelligence import (
    ChannelFeedbackRead,
    DailyFeedbackRead,
    RatingDistributionRead,
)
from app.schemas.inventory import InventoryProductRead
from app.schemas.market_advanced_insights import MarketAdvancedInsightsResponse
from app.schemas.predictive import PredictiveReadinessRead
from app.schemas.product_availability import ProductAvailabilitySummaryRead
from app.schemas.predictive_forecast import (
    ForecastMetricRead,
    ObservedProductForecastRead,
)
from app.schemas.sales import DailySalesRead, TopProductRead
from app.schemas.sentiment import (
    SentimentAspectSummaryRead,
    SentimentDistributionRead,
)


class DecisionContextPeriodRead(BaseModel):
    start_date: date
    end_date: date
    timezone: str
    lookback_days: int


class DecisionSalesContextRead(BaseModel):
    total_revenue: Decimal
    transaction_count: int
    average_order_value: Decimal
    units_sold: Decimal
    daily_sales: list[DailySalesRead]
    top_products: list[TopProductRead]


class DecisionInventoryContextRead(BaseModel):
    inventory_safety: dict[str, str]
    latest_snapshot_date: date | None
    oldest_snapshot_date: date | None
    product_count: int
    products_without_snapshot: int
    total_units: Decimal | None
    low_stock_count: int | None
    out_of_stock_count: int | None
    reorder_level_unset_count: int | None
    total_inventory_value: Decimal | None
    unvalued_product_count: int | None
    products_truncated: bool
    products: list[InventoryProductRead]


class DecisionCustomerContextRead(BaseModel):
    total_reviews: int
    average_rating: Decimal | None
    rating_distribution: list[RatingDistributionRead]
    daily_feedback: list[DailyFeedbackRead]
    channel_breakdown: list[ChannelFeedbackRead]


class DecisionSentimentContextRead(BaseModel):
    analysis_scope: Literal["all_available_history"]
    total_reviews: int
    analyzed_reviews: int
    pending_reviews: int
    sentiment_distribution: list[SentimentDistributionRead]
    aspect_summary: list[SentimentAspectSummaryRead]


class DecisionPredictiveContextRead(BaseModel):
    generated_at: datetime
    lookback_days: int
    horizon_days: int
    forecast_status: Literal["ready", "insufficient_data"]
    revenue_forecast: ForecastMetricRead | None
    observed_sales_forecasts: list[ObservedProductForecastRead]
    product_forecasts_truncated: bool
    readiness: PredictiveReadinessRead


class DecisionSourceQualityRead(BaseModel):
    status: Literal[
        "complete",
        "partial",
        "unavailable",
        "unknown",
        "stale",
        "blocked",
        "no_data",
        "no_catalogue",
    ]
    reasons: list[str]


class DecisionDataQualityRead(BaseModel):
    overall_status: Literal["complete", "partial", "limited"]
    sales: DecisionSourceQualityRead
    inventory: DecisionSourceQualityRead
    customer: DecisionSourceQualityRead
    sentiment: DecisionSourceQualityRead
    availability: DecisionSourceQualityRead
    predictive: DecisionSourceQualityRead
    market: DecisionSourceQualityRead


class DecisionContextRead(BaseModel):
    """Read-only, business-scoped context for deterministic decision rules."""

    business_id: UUID
    business_name: str
    business_type: str
    generated_at: datetime

    period: DecisionContextPeriodRead

    sales: DecisionSalesContextRead
    inventory: DecisionInventoryContextRead
    customer: DecisionCustomerContextRead
    availability: ProductAvailabilitySummaryRead
    sentiment: DecisionSentimentContextRead
    predictive: DecisionPredictiveContextRead
    market: MarketAdvancedInsightsResponse

    data_quality: DecisionDataQualityRead
