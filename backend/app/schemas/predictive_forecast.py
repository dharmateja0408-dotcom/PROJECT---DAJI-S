from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.predictive import PredictiveReadinessRead


ForecastModel = Literal["seasonal_naive_7", "moving_average_7"]


class ForecastPointRead(BaseModel):
    forecast_date: date
    predicted_value: Decimal


class ForecastModelMetricsRead(BaseModel):
    mae: Decimal
    wape_percent: Decimal | None


class ForecastMetricRead(BaseModel):
    metric: Literal["daily_revenue", "daily_observed_units"]
    model_name: ForecastModel
    horizon_days: int
    history_days: int
    backtest_days: int
    backtest_mae: Decimal
    backtest_wape_percent: Decimal | None
    model_comparison: dict[str, ForecastModelMetricsRead]
    forecast_points: list[ForecastPointRead]


class ObservedProductForecastRead(BaseModel):
    sku: str
    product_name: str
    forecast: ForecastMetricRead


class PredictiveForecastRead(BaseModel):
    business_id: UUID
    business_timezone: str
    generated_at: datetime
    lookback_days: int
    horizon_days: int
    period_start: date
    period_end: date
    forecast_status: Literal["ready", "insufficient_data"]
    readiness: PredictiveReadinessRead
    revenue_forecast: ForecastMetricRead | None
    observed_sales_forecasts: list[ObservedProductForecastRead]
    product_forecasts_truncated: bool
