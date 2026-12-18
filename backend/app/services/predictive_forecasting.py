from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import Product, SalesLineItem
from app.services.forecasting_engine import forecast_daily_series
from app.services.predictive_readiness import get_predictive_readiness


ZERO_REVENUE = Decimal("0.00")
ZERO_UNITS = Decimal("0.000")


def _build_forecast_metric(
    *,
    values: list[Decimal],
    metric: str,
    quantum: Decimal,
    period_end,
    horizon_days: int,
) -> dict:
    result = forecast_daily_series(
        values,
        horizon_days=horizon_days,
        quantum=quantum,
    )

    return {
        "metric": metric,
        "model_name": result["model_name"],
        "horizon_days": result["horizon_days"],
        "history_days": result["history_days"],
        "backtest_days": result["backtest_days"],
        "backtest_mae": result["backtest_mae"],
        "backtest_wape_percent": result["backtest_wape_percent"],
        "model_comparison": result["model_comparison"],
        "forecast_points": [
            {
                "forecast_date": period_end + timedelta(days=index + 1),
                "predicted_value": value,
            }
            for index, value in enumerate(result["forecast_values"])
        ],
    }


def get_predictive_forecast(
    db: Session,
    *,
    business_id: UUID,
    business_timezone: str,
    lookback_days: int = 90,
    horizon_days: int = 7,
    product_limit: int = 20,
    evaluated_at: datetime | None = None,
) -> dict:
    """
    Forecast daily revenue and observed product sales.

    The complete requested historical date range must have active,
    matching-timezone sales coverage declarations.

    Zero-sales dates are filled only after that complete coverage
    requirement is satisfied.

    Product forecasts represent recorded sales, not unconstrained
    customer demand. Stockout-adjusted demand is not estimated.
    """
    if not 28 <= lookback_days <= 365:
        raise ValueError("lookback_days must be between 28 and 365.")

    if not 1 <= horizon_days <= 28:
        raise ValueError("horizon_days must be between 1 and 28.")

    if not 1 <= product_limit <= 50:
        raise ValueError("product_limit must be between 1 and 50.")

    zone = ZoneInfo(business_timezone)
    now = evaluated_at or datetime.now(timezone.utc)

    if now.tzinfo is None:
        raise ValueError("evaluated_at must be timezone-aware.")

    readiness = get_predictive_readiness(
        db,
        business_id=business_id,
        business_timezone=business_timezone,
        lookback_days=lookback_days,
        evaluated_at=now,
    )

    period_start = readiness["period_start"]
    period_end = readiness["period_end"]

    result = {
        "business_id": business_id,
        "business_timezone": business_timezone,
        "generated_at": now,
        "lookback_days": lookback_days,
        "horizon_days": horizon_days,
        "period_start": period_start,
        "period_end": period_end,
        "forecast_status": "insufficient_data",
        "readiness": readiness,
        "revenue_forecast": None,
        "observed_sales_forecasts": [],
        "product_forecasts_truncated": False,
    }

    # Never generate a forecast from an incomplete historical period.
    if not readiness["revenue_forecast_ready"]:
        return result

    local_sale_date = cast(
        func.timezone(
            business_timezone,
            SalesLineItem.transaction_date,
        ),
        Date,
    ).label("sale_date")

    local_start = datetime.combine(
        period_start,
        datetime.min.time(),
        tzinfo=zone,
    ).astimezone(timezone.utc)

    local_end = datetime.combine(
        period_end + timedelta(days=1),
        datetime.min.time(),
        tzinfo=zone,
    ).astimezone(timezone.utc)

    common_filters = (
        SalesLineItem.business_id == business_id,
        SalesLineItem.transaction_date >= local_start,
        SalesLineItem.transaction_date < local_end,
    )

    # Daily revenue, grouped by the business-local calendar date.
    revenue_statement = (
        select(
            local_sale_date,
            func.sum(SalesLineItem.net_amount).label("revenue"),
        )
        .where(*common_filters)
        .group_by(local_sale_date)
        .order_by(local_sale_date.asc())
    )

    revenue_rows = db.execute(revenue_statement).all()

    revenue_by_date = {
        row.sale_date: Decimal(row.revenue or ZERO_REVENUE)
        for row in revenue_rows
    }

    historical_dates = [
        period_start + timedelta(days=index)
        for index in range(lookback_days)
    ]

    # This zero-filling is permitted only because coverage was verified.
    daily_revenue = [
        revenue_by_date.get(day, ZERO_REVENUE)
        for day in historical_dates
    ]

    result["revenue_forecast"] = _build_forecast_metric(
        values=daily_revenue,
        metric="daily_revenue",
        quantum=Decimal("0.01"),
        period_end=period_end,
        horizon_days=horizon_days,
    )

    if readiness["observed_product_sales_forecast_ready"]:
        # Rank products by observed units, then revenue.
        product_statement = (
            select(
                SalesLineItem.sku,
                Product.product_name,
                func.sum(SalesLineItem.quantity).label("units_sold"),
                func.sum(SalesLineItem.net_amount).label("revenue"),
            )
            .join(
                Product,
                (Product.business_id == SalesLineItem.business_id)
                & (Product.sku == SalesLineItem.sku),
            )
            .where(*common_filters)
            .group_by(
                SalesLineItem.sku,
                Product.product_name,
            )
            .order_by(
                func.sum(SalesLineItem.quantity).desc(),
                func.sum(SalesLineItem.net_amount).desc(),
                SalesLineItem.sku.asc(),
            )
            .limit(product_limit + 1)
        )

        product_rows = db.execute(product_statement).all()

        result["product_forecasts_truncated"] = (
            len(product_rows) > product_limit
        )
        selected_products = product_rows[:product_limit]

        selected_skus = [row.sku for row in selected_products]

        if selected_skus:
            product_daily_statement = (
                select(
                    SalesLineItem.sku,
                    local_sale_date,
                    func.sum(SalesLineItem.quantity).label("units_sold"),
                )
                .where(
                    *common_filters,
                    SalesLineItem.sku.in_(selected_skus),
                )
                .group_by(
                    SalesLineItem.sku,
                    local_sale_date,
                )
            )

            product_daily_rows = db.execute(
                product_daily_statement
            ).all()

            product_daily = {
                row.sku: {}
                for row in selected_products
            }

            for row in product_daily_rows:
                product_daily[row.sku][row.sale_date] = Decimal(
                    row.units_sold or ZERO_UNITS
                )

            forecasts = []

            for product in selected_products:
                values = [
                    product_daily[product.sku].get(day, ZERO_UNITS)
                    for day in historical_dates
                ]

                forecasts.append({
                    "sku": product.sku,
                    "product_name": product.product_name,
                    "forecast": _build_forecast_metric(
                        values=values,
                        metric="daily_observed_units",
                        quantum=Decimal("0.001"),
                        period_end=period_end,
                        horizon_days=horizon_days,
                    ),
                })

            result["observed_sales_forecasts"] = forecasts

    result["forecast_status"] = "ready"
    return result
