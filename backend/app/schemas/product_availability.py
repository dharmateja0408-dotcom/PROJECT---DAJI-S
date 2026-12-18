from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class ProductAvailabilityProductRead(BaseModel):
    sku: str
    product_name: str
    category: str | None

    evidence_days: int
    complete_observation_days: int
    partial_observation_days: int
    unknown_calendar_days: int

    full_stockout_days: int
    partial_stockout_days: int
    complete_no_stockout_days: int

    observed_minutes: int
    available_minutes: int
    observed_unavailable_minutes: int
    complete_observation_unavailable_minutes: int

    evidence_coverage_percent: Decimal
    complete_observation_coverage_percent: Decimal
    observed_availability_percent: Decimal | None


class ProductAvailabilitySummaryRead(BaseModel):
    business_id: UUID
    requested_start_date: date
    requested_end_date: date
    calendar_days: int

    catalogue_product_count: int
    product_day_slots: int
    products_with_evidence: int
    products_without_evidence: int

    evidence_product_days: int
    complete_observation_product_days: int
    partial_observation_product_days: int
    unknown_product_days: int

    full_stockout_product_days: int
    partial_stockout_product_days: int
    complete_no_stockout_product_days: int

    observed_minutes: int
    available_minutes: int
    observed_unavailable_minutes: int
    complete_observation_unavailable_minutes: int

    evidence_coverage_percent: Decimal
    complete_observation_coverage_percent: Decimal
    observed_availability_percent: Decimal | None

    products_returned: int
    products_truncated: int
    products: list[ProductAvailabilityProductRead]
