from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


ComparisonStatus = Literal[
    "comparable",
    "no_verified_observation",
    "currency_mismatch",
    "unit_mismatch",
    "local_price_not_positive",
]

PricePosition = Literal[
    "competitor_cheaper",
    "same_price",
    "competitor_more_expensive",
]


class MarketPriceComparisonItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mapping_id: UUID
    competitor_id: UUID
    competitor_name: str
    local_sku: str
    product_name: str
    local_selling_price: Decimal
    local_currency_code: str
    local_price_unit: str
    observation_id: UUID | None
    observed_at: datetime | None
    captured_at: datetime | None
    competitor_price: Decimal | None
    competitor_currency_code: str | None
    competitor_price_unit: str | None
    source_id: UUID | None
    source_name: str | None
    is_promotion: bool
    promotion_description: str | None
    comparison_status: ComparisonStatus
    price_position: PricePosition | None
    price_difference_amount: Decimal | None
    price_difference_percent: Decimal | None
    is_stale: bool | None
    verified_observation_count: int
    unverified_observation_count: int
    rejected_observation_count: int


class MarketPriceComparisonResponse(BaseModel):
    business_id: UUID
    generated_at: datetime
    local_currency_code: str
    stale_after_days: int
    total_mappings: int
    returned_items_count: int
    returned_comparable_count: int
    returned_no_verified_observation_count: int
    returned_incompatible_count: int
    returned_stale_count: int
    items: list[MarketPriceComparisonItem]


class MarketPriceHistoryPoint(BaseModel):
    observation_id: UUID
    observed_at: datetime
    captured_at: datetime
    observed_price: Decimal
    currency_code: str
    price_unit: str
    is_promotion: bool
    promotion_description: str | None
    source_id: UUID
    source_name: str | None
    source_reference_url: str | None


class MarketPriceHistoryResponse(BaseModel):
    business_id: UUID
    mapping_id: UUID
    competitor_id: UUID
    competitor_name: str
    local_sku: str
    product_name: str
    observations: list[MarketPriceHistoryPoint]


class MarketPromotionItem(BaseModel):
    observation_id: UUID
    mapping_id: UUID
    competitor_id: UUID
    competitor_name: str
    local_sku: str
    product_name: str
    observed_at: datetime
    observed_price: Decimal
    currency_code: str
    price_unit: str
    promotion_description: str
    source_id: UUID
    source_name: str | None
    source_reference_url: str | None


class MarketPromotionsResponse(BaseModel):
    business_id: UUID
    total: int
    items: list[MarketPromotionItem]
