from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.db.models import Business
from app.services.customer_intelligence import (
    get_customer_intelligence_summary,
)
from app.services.inventory_analytics import get_inventory_summary
from app.services.market_advanced_insights import get_market_advanced_insights
from app.services.predictive_forecasting import get_predictive_forecast
from app.services.sales_analytics import get_sales_summary
from app.services.sentiment_analysis import get_sentiment_summary


def _source_quality(status: str, reasons: list[str]) -> dict:
    return {
        "status": status,
        "reasons": reasons,
    }


def _build_data_quality(
    *,
    sales: dict,
    inventory: dict,
    customer: dict,
    sentiment: dict,
    predictive: dict,
    readiness: dict,
    market: dict,
) -> dict:
    # Sales coverage is an owner/manager declaration, not independent
    # verification of the POS source.
    if not readiness["sales_coverage"]["is_complete"]:
        sales_quality = _source_quality(
            "partial",
            [
                "The requested period has incomplete active sales "
                "coverage declarations."
            ],
        )
    elif sales["transaction_count"] == 0:
        sales_quality = _source_quality(
            "no_data",
            [
                "Sales coverage is owner/manager declared, but no sales "
                "transactions were recorded in the requested period."
            ],
        )
    else:
        sales_quality = _source_quality(
            "complete",
            [
                "The requested period is covered by active, "
                "matching-timezone sales declarations.",
                "Coverage is owner/manager declared, not independently "
                "verified against the POS source.",
            ],
        )

    # Inventory quality uses catalogue-wide counts from readiness and
    # latest-snapshot analytics. Historical snapshots are not added.
    catalogue_count = readiness["catalogue_product_count"]
    missing_inventory = inventory["products_without_snapshot"]
    stale_inventory = readiness["stale_inventory_product_count"]

    if inventory.get("inventory_safety", {}).get("status") == "unverified":
        inventory_quality = _source_quality("unknown", [inventory["inventory_safety"]["reason"]])
    elif catalogue_count == 0:
        inventory_quality = _source_quality(
            "no_catalogue",
            ["No products exist in the business catalogue."],
        )
    elif inventory["product_count"] == 0:
        inventory_quality = _source_quality(
            "unknown",
            [
                "No inventory snapshots are available for the product "
                "catalogue. Current stock is unknown.",
            ],
        )
    elif stale_inventory:
        inventory_quality = _source_quality(
            "stale",
            [
                f"{stale_inventory} products have inventory snapshots "
                "older than the configured freshness threshold.",
                f"{missing_inventory} catalogue products have no "
                "inventory snapshot.",
            ],
        )
    elif missing_inventory:
        inventory_quality = _source_quality(
            "partial",
            [
                f"{missing_inventory} catalogue products have no "
                "inventory snapshot.",
            ],
        )
    else:
        inventory_quality = _source_quality(
            "complete",
            [
                "Every catalogue product has an inventory snapshot, "
                "and no stale products were reported.",
            ],
        )

    # Customer feedback is an observed sample, not necessarily a census
    # of every customer.
    if customer["total_reviews"] == 0:
        customer_quality = _source_quality(
            "no_data",
            ["No customer feedback was recorded in the requested period."],
        )
    else:
        customer_quality = _source_quality(
            "partial",
            [
                f"{customer['total_reviews']} recorded feedback entries "
                "were summarized for the requested period.",
                "Feedback is an observed sample and is not proof of "
                "complete representation of the customer population.",
            ],
        )

    # Sentiment is an all-available-history aggregate. The sentiment
    # service returns only analyses that are current for the review hash,
    # model name, and prompt version.
    if sentiment["total_reviews"] == 0:
        sentiment_quality = _source_quality(
            "no_data",
            ["No customer reviews are available for sentiment analysis."],
        )
    elif sentiment["pending_reviews"] > 0:
        sentiment_quality = _source_quality(
            "partial",
            [
                f"{sentiment['analyzed_reviews']} of "
                f"{sentiment['total_reviews']} reviews have current "
                "persisted sentiment analyses.",
                f"{sentiment['pending_reviews']} reviews remain unanalyzed "
                "or require re-analysis.",
                "Sentiment scope is all available history, not the "
                "selected decision period.",
            ],
        )
    else:
        sentiment_quality = _source_quality(
            "complete",
            [
                f"All {sentiment['analyzed_reviews']} available reviews "
                "have current persisted sentiment analyses.",
                "Sentiment scope is all available history, not the "
                "selected decision period.",
            ],
        )

    # Availability requires explicit evidence. Missing records remain
    # unknown, and partial observations are not treated as full-day facts.
    availability = readiness["availability_summary"]

    if availability["catalogue_product_count"] == 0:
        availability_quality = _source_quality(
            "no_catalogue",
            ["No products exist for availability coverage evaluation."],
        )
    elif availability["evidence_product_days"] == 0:
        availability_quality = _source_quality(
            "unknown",
            [
                "No product availability evidence was recorded in "
                "the requested period. Availability remains unknown.",
            ],
        )
    elif (
        availability["unknown_product_days"] > 0
        or availability["partial_observation_product_days"] > 0
    ):
        availability_quality = _source_quality(
            "partial",
            [
                f"{availability['evidence_product_days']} of "
                f"{availability['product_day_slots']} product-calendar "
                "dates have evidence.",
                f"{availability['unknown_product_days']} product-calendar "
                "dates remain unknown.",
                f"{availability['partial_observation_product_days']} "
                "dates contain partial observations.",
            ],
        )
    else:
        availability_quality = _source_quality(
            "complete",
            [
                "Every product-calendar date in the requested period "
                "has a complete observation.",
            ],
        )

    # A revenue forecast can be ready while demand-corrected forecasting
    # and automated reordering remain unavailable.
    if (
        predictive["forecast_status"] == "ready"
        and readiness["observed_product_sales_forecast_ready"]
    ):
        predictive_quality = _source_quality(
            "complete",
            [
                "The revenue forecast passed its readiness requirements.",
                "Product forecasts represent observed sales, not "
                "unconstrained demand.",
            ],
        )
    elif predictive["forecast_status"] == "ready":
        predictive_quality = _source_quality(
            "partial",
            [
                "The revenue forecast is available, but product-level "
                "observed sales forecasts are not ready.",
                "Stockout-adjusted demand is not estimated.",
            ],
        )
    else:
        predictive_quality = _source_quality(
            "blocked",
            readiness["blockers"]
            or ["The revenue forecast is not currently available."],
        )

    market_coverage = market.get("coverage", {})
    market_total = int(market_coverage.get("total_active_mappings", 0) or 0)
    market_analyzed = int(market_coverage.get("analyzed_active_mappings", 0) or 0)
    market_verified = int(market_coverage.get("mappings_with_verified_observation", 0) or 0)
    market_comparable = int(market_coverage.get("mappings_with_current_comparable_price", 0) or 0)
    market_truncated = bool(market_coverage.get("mappings_truncated", False))

    if market_total == 0:
        market_quality = _source_quality(
            "no_data",
            ["No active competitor-product mappings are registered for market analysis."],
        )
    elif market_verified == 0:
        market_quality = _source_quality(
            "partial",
            [
                f"{market_total} active mappings exist, but none has a verified market observation.",
                "Unverified and rejected observations are excluded from decision intelligence.",
            ],
        )
    elif market_truncated or market_comparable < market_analyzed or market_analyzed < market_total:
        reasons = [
            f"{market_comparable} of {market_analyzed} analyzed active mappings have fresh, compatible verified prices.",
            f"{market_total - market_verified} active mappings have no verified observation." if market_total > market_verified else "Some mappings have stale or incompatible latest observations.",
        ]
        if market_truncated:
            reasons.append("The market mapping analysis limit was reached; coverage is calculated over the analyzed subset.")
        market_quality = _source_quality("partial", reasons)
    else:
        market_quality = _source_quality(
            "complete",
            [
                f"All {market_total} active mappings have fresh, compatible verified competitor prices.",
                "Market signals are descriptive and do not account for margin or demand elasticity.",
            ],
        )

    qualities = [
        sales_quality,
        inventory_quality,
        customer_quality,
        sentiment_quality,
        availability_quality,
        predictive_quality,
        market_quality,
    ]

    statuses = {item["status"] for item in qualities}

    if statuses == {"complete"}:
        overall_status = "complete"
    elif statuses.intersection(
        {
            "unknown",
            "stale",
            "blocked",
            "unavailable",
            "no_data",
            "no_catalogue",
        }
    ):
        overall_status = "limited"
    else:
        overall_status = "partial"

    return {
        "overall_status": overall_status,
        "sales": sales_quality,
        "inventory": inventory_quality,
        "customer": customer_quality,
        "sentiment": sentiment_quality,
        "availability": availability_quality,
        "predictive": predictive_quality,
        "market": market_quality,
    }


def build_decision_context(
    db: Session,
    *,
    business: Business,
    lookback_days: int = 90,
    forecast_horizon_days: int = 7,
    evaluated_at: datetime | None = None,
) -> dict:
    """
    Build a read-only, business-scoped context for decision intelligence.

    Reuses existing analytics services. Does not write to the database,
    trigger sentiment analysis, or generate recommendations.

    Sentiment is explicitly scoped to all available history because the
    existing sentiment summary service does not accept date filters.
    """
    if not 28 <= lookback_days <= 365:
        raise ValueError("lookback_days must be between 28 and 365.")

    if not 1 <= forecast_horizon_days <= 28:
        raise ValueError(
            "forecast_horizon_days must be between 1 and 28."
        )

    if not business.timezone:
        raise ValueError("The business timezone is required.")

    zone = ZoneInfo(business.timezone)
    now = evaluated_at or datetime.now(timezone.utc)

    if now.tzinfo is None:
        raise ValueError("evaluated_at must be timezone-aware.")

    business_today = now.astimezone(zone).date()
    period_end = business_today - timedelta(days=1)
    period_start = period_end - timedelta(days=lookback_days - 1)

    # Each existing analytics service enforces business_id scoping.
    sales_summary = get_sales_summary(
        db,
        business_id=business.id,
        business_timezone=business.timezone,
        start_date=period_start,
        end_date=period_end,
        top_products_limit=10,
        recent_limit=0,
    )

    inventory_summary = get_inventory_summary(
        db,
        business_id=business.id,
        product_limit=50,
    )

    customer_summary = get_customer_intelligence_summary(
        db,
        business_id=business.id,
        business_timezone=business.timezone,
        start_date=period_start,
        end_date=period_end,
        recent_limit=0,
    )

    sentiment_summary = get_sentiment_summary(
        db,
        business_id=business.id,
    )

    # The forecast service calculates readiness and availability summary.
    # Reusing them avoids a second availability/readiness database query.
    forecast_result = get_predictive_forecast(
        db,
        business_id=business.id,
        business_timezone=business.timezone,
        lookback_days=lookback_days,
        horizon_days=forecast_horizon_days,
        product_limit=20,
        evaluated_at=now,
    )

    readiness = forecast_result["readiness"]
    availability_summary = readiness["availability_summary"]
    market_summary = get_market_advanced_insights(
        db,
        business_id=business.id,
        window_days=lookback_days,
        evaluated_at=now,
    )

    data_quality = _build_data_quality(
        sales=sales_summary,
        inventory=inventory_summary,
        customer=customer_summary,
        sentiment=sentiment_summary,
        predictive=forecast_result,
        readiness=readiness,
        market=market_summary,
    )

    return {
        "business_id": business.id,
        "business_name": business.name,
        "business_type": business.business_type,
        "generated_at": now,
        "period": {
            "start_date": period_start,
            "end_date": period_end,
            "timezone": business.timezone,
            "lookback_days": lookback_days,
        },
        "sales": {
            "total_revenue": sales_summary["total_revenue"],
            "transaction_count": sales_summary["transaction_count"],
            "average_order_value": sales_summary["average_order_value"],
            "units_sold": sales_summary["units_sold"],
            "daily_sales": sales_summary["daily_sales"],
            "top_products": sales_summary["top_products"],
        },
        "inventory": {
            "inventory_safety": inventory_summary["inventory_safety"],
            "latest_snapshot_date": (
                inventory_summary["latest_snapshot_date"]
            ),
            "oldest_snapshot_date": (
                inventory_summary["oldest_snapshot_date"]
            ),
            "product_count": inventory_summary["product_count"],
            "products_without_snapshot": (
                inventory_summary["products_without_snapshot"]
            ),
            "total_units": inventory_summary["total_units"],
            "low_stock_count": inventory_summary["low_stock_count"],
            "out_of_stock_count": inventory_summary["out_of_stock_count"],
            "reorder_level_unset_count": (
                inventory_summary["reorder_level_unset_count"]
            ),
            "total_inventory_value": (
                inventory_summary["total_inventory_value"]
            ),
            "unvalued_product_count": (
                inventory_summary["unvalued_product_count"]
            ),
            "products_truncated": inventory_summary["products_truncated"],
            "products": inventory_summary["products"],
        },
        "customer": {
            "total_reviews": customer_summary["total_reviews"],
            "average_rating": customer_summary["average_rating"],
            "rating_distribution": (
                customer_summary["rating_distribution"]
            ),
            "daily_feedback": customer_summary["daily_feedback"],
            "channel_breakdown": customer_summary["channel_breakdown"],
        },
        "availability": availability_summary,
        "sentiment": {
            "analysis_scope": "all_available_history",
            "total_reviews": sentiment_summary["total_reviews"],
            "analyzed_reviews": sentiment_summary["analyzed_reviews"],
            "pending_reviews": sentiment_summary["pending_reviews"],
            "sentiment_distribution": (
                sentiment_summary["sentiment_distribution"]
            ),
            "aspect_summary": sentiment_summary["aspect_summary"],
        },
        "market": market_summary,
        "predictive": {
            "generated_at": forecast_result["generated_at"],
            "lookback_days": forecast_result["lookback_days"],
            "horizon_days": forecast_result["horizon_days"],
            "forecast_status": forecast_result["forecast_status"],
            "revenue_forecast": forecast_result["revenue_forecast"],
            "observed_sales_forecasts": (
                forecast_result["observed_sales_forecasts"]
            ),
            "product_forecasts_truncated": (
                forecast_result["product_forecasts_truncated"]
            ),
            "readiness": readiness,
        },
        "data_quality": data_quality,
    }
