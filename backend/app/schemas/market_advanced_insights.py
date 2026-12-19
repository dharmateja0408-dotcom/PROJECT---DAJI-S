from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


PriceDirection = Literal["increasing", "decreasing", "unchanged"]
MarketPositionSignal = Literal[
    "local_price_below_competitor_median",
    "local_price_above_competitor_median",
    "price_parity_with_competitor_median",
    "insufficient_competitor_coverage",
]


class MarketCoverageMetrics(BaseModel):
    analyzed_active_mappings: int
    total_active_mappings: int
    mappings_with_verified_observation: int
    mappings_with_current_comparable_price: int
    mappings_missing_verified_observation: int
    mappings_with_incompatible_latest_price: int
    mappings_with_stale_latest_price: int
    verified_observations_in_window: int
    unverified_observations_in_window: int
    rejected_observations_in_window: int
    verified_mapping_coverage_percent: Decimal
    current_comparable_mapping_coverage_percent: Decimal
    mappings_truncated: bool


class MarketPriceMovementItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mapping_id: UUID
    competitor_id: UUID
    competitor_name: str
    local_sku: str
    product_name: str
    local_selling_price: Decimal
    currency_code: str
    price_unit: str
    observation_count: int
    first_observed_at: datetime
    first_observed_price: Decimal
    latest_observed_at: datetime
    latest_observed_price: Decimal
    price_change_amount: Decimal
    price_change_percent: Decimal
    minimum_observed_price: Decimal
    maximum_observed_price: Decimal
    average_observed_price: Decimal
    volatility_percent: Decimal
    price_direction: PriceDirection
    promotion_observation_count: int
    is_stale: bool


class MarketPromotionPatternItem(BaseModel):
    mapping_id: UUID
    competitor_id: UUID
    competitor_name: str
    local_sku: str
    product_name: str
    currency_code: str
    price_unit: str
    verified_observation_count: int
    promotion_observation_count: int
    promotion_observation_rate_percent: Decimal
    distinct_promotion_dates: int
    first_promotion_at: datetime
    latest_promotion_at: datetime


class MarketProductOpportunityItem(BaseModel):
    local_sku: str
    product_name: str
    local_selling_price: Decimal
    currency_code: str
    price_unit: str
    comparable_competitor_count: int
    median_competitor_price: Decimal | None
    minimum_competitor_price: Decimal | None
    maximum_competitor_price: Decimal | None
    local_minus_median_amount: Decimal | None
    local_minus_median_percent: Decimal | None
    signal: MarketPositionSignal


class MarketAdvancedInsightsResponse(BaseModel):
    business_id: UUID
    generated_at: datetime
    window_days: int
    window_start: datetime
    stale_after_days: int
    local_currency_code: str
    coverage: MarketCoverageMetrics
    price_movements: list[MarketPriceMovementItem]
    promotion_patterns: list[MarketPromotionPatternItem]
    product_opportunities: list[MarketProductOpportunityItem]
    analysis_notes: list[str]
    observations_truncated: bool
