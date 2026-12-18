from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.sales_coverage import SalesCoverageSummaryRead
from app.schemas.product_availability import ProductAvailabilitySummaryRead


class PredictiveReadinessRead(BaseModel):
    business_id: UUID
    business_timezone: str
    evaluated_at: datetime

    lookback_days: int
    period_start: date
    period_end: date
    minimum_history_days: int
    recommended_history_days: int

    sales_coverage: SalesCoverageSummaryRead
    availability_summary: ProductAvailabilitySummaryRead

    sales_transaction_count: int
    sales_days_with_transactions: int
    products_with_sales: int
    historical_revenue: Decimal
    historical_units_sold: Decimal

    catalogue_product_count: int
    products_with_inventory_snapshot: int
    products_without_inventory_snapshot: int
    latest_inventory_snapshot_date: date | None
    stale_inventory_product_count: int

    products_missing_supplier_lead_time: int
    products_missing_reorder_level: int

    revenue_forecast_ready: bool
    observed_product_sales_forecast_ready: bool
    stockout_adjusted_demand_ready: bool
    reorder_recommendations_ready: bool

    blockers: list[str]
    capability_limitations: list[str]
    warnings: list[str]
