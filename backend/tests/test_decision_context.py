from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from app.services import decision_context


BUSINESS_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
EVALUATED_AT = datetime(2026, 12, 17, 20, 0, tzinfo=timezone.utc)


def quality_inputs():
    return {
        "sales": {"transaction_count": 5},
        "inventory": {
            "product_count": 1,
            "products_without_snapshot": 0,
        },
        "customer": {"total_reviews": 4},
        "sentiment": {
            "total_reviews": 4,
            "analyzed_reviews": 4,
            "pending_reviews": 0,
        },
        "predictive": {"forecast_status": "ready"},
        "readiness": {
            "sales_coverage": {"is_complete": True},
            "catalogue_product_count": 1,
            "stale_inventory_product_count": 0,
            "availability_summary": {
                "catalogue_product_count": 1,
                "product_day_slots": 90,
                "evidence_product_days": 90,
                "unknown_product_days": 0,
                "partial_observation_product_days": 0,
            },
            "observed_product_sales_forecast_ready": True,
            "blockers": [],
        },

        "market": {"coverage": {"total_active_mappings": 1, "analyzed_active_mappings": 1, "mappings_with_verified_observation": 1, "mappings_with_current_comparable_price": 1, "mappings_truncated": False}},
    }


def test_data_quality_classifies_complete_sources_correctly():
    inputs = quality_inputs()

    result = decision_context._build_data_quality(**inputs)

    assert result["sales"]["status"] == "complete"
    assert result["inventory"]["status"] == "complete"

    # Customer feedback is an observed sample, not a census.
    assert result["customer"]["status"] == "partial"

    assert result["sentiment"]["status"] == "complete"
    assert result["availability"]["status"] == "complete"
    assert result["predictive"]["status"] == "complete"

    # A partial customer sample prevents an overall complete status.
    assert result["overall_status"] == "partial"


def test_data_quality_reports_missing_data_as_limited():
    inputs = quality_inputs()

    inputs["sales"]["transaction_count"] = 0

    inputs["inventory"].update({
        "product_count": 0,
        "products_without_snapshot": 1,
    })

    inputs["customer"]["total_reviews"] = 0

    inputs["sentiment"].update({
        "total_reviews": 0,
        "analyzed_reviews": 0,
        "pending_reviews": 0,
    })

    inputs["readiness"].update({
        "catalogue_product_count": 0,
        "observed_product_sales_forecast_ready": False,
        "blockers": ["Insufficient sales history."],
    })

    inputs["readiness"]["availability_summary"].update({
        "catalogue_product_count": 0,
        "product_day_slots": 0,
        "evidence_product_days": 0,
        "unknown_product_days": 0,
        "partial_observation_product_days": 0,
    })

    inputs["predictive"]["forecast_status"] = "insufficient_data"

    result = decision_context._build_data_quality(**inputs)

    assert result["sales"]["status"] == "no_data"
    assert result["inventory"]["status"] == "no_catalogue"
    assert result["customer"]["status"] == "no_data"
    assert result["sentiment"]["status"] == "no_data"
    assert result["availability"]["status"] == "no_catalogue"
    assert result["predictive"]["status"] == "blocked"
    assert result["overall_status"] == "limited"


def test_data_quality_distinguishes_stale_and_unknown_evidence():
    inputs = quality_inputs()

    inputs["inventory"].update({
        "product_count": 1,
        "products_without_snapshot": 1,
    })
    inputs["readiness"]["stale_inventory_product_count"] = 1

    inputs["readiness"]["availability_summary"].update({
        "product_day_slots": 90,
        "evidence_product_days": 0,
        "unknown_product_days": 90,
        "partial_observation_product_days": 0,
    })

    inputs["readiness"]["observed_product_sales_forecast_ready"] = False
    inputs["predictive"]["forecast_status"] = "insufficient_data"

    result = decision_context._build_data_quality(**inputs)

    assert result["inventory"]["status"] == "stale"
    assert result["availability"]["status"] == "unknown"
    assert result["predictive"]["status"] == "blocked"
    assert result["overall_status"] == "limited"


def test_data_quality_marks_incomplete_coverage_and_pending_sentiment():
    inputs = quality_inputs()

    inputs["readiness"]["sales_coverage"]["is_complete"] = False
    inputs["sentiment"].update({
        "total_reviews": 5,
        "analyzed_reviews": 3,
        "pending_reviews": 2,
    })

    inputs["readiness"]["availability_summary"].update({
        "product_day_slots": 90,
        "evidence_product_days": 80,
        "unknown_product_days": 5,
        "partial_observation_product_days": 5,
    })

    result = decision_context._build_data_quality(**inputs)

    assert result["sales"]["status"] == "partial"
    assert result["sentiment"]["status"] == "partial"
    assert result["availability"]["status"] == "partial"


def test_build_context_uses_business_timezone_and_excludes_private_details(
    monkeypatch,
):
    calls = {}
    db = object()

    business = SimpleNamespace(
        id=BUSINESS_ID,
        name="DAJIS Test Store",
        business_type="supermarket",
        timezone="Asia/Kolkata",
    )

    sales_summary = {
        "total_revenue": Decimal("1000.00"),
        "transaction_count": 5,
        "average_order_value": Decimal("200.00"),
        "units_sold": Decimal("20"),
        "daily_sales": [],
        "top_products": [],
        "recent_transactions": [
            {"transaction_id": "PRIVATE-TRANSACTION-123"}
        ],
    }

    inventory_summary = {
        "inventory_safety": {"status": "unverified", "reason": "Inventory data not yet verified"},
        "latest_snapshot_date": date(2026, 12, 17),
        "oldest_snapshot_date": date(2026, 12, 17),
        "product_count": 1,
        "products_without_snapshot": 0,
        "total_units": None,
        "low_stock_count": None,
        "out_of_stock_count": None,
        "reorder_level_unset_count": None,
        "total_inventory_value": None,
        "unvalued_product_count": None,
        "products_truncated": False,
        "products": [],
    }

    customer_summary = {
        "total_reviews": 4,
        "average_rating": Decimal("4.50"),
        "rating_distribution": [],
        "daily_feedback": [],
        "channel_breakdown": [],
        "recent_reviews": [
            {"review_text": "PRIVATE CUSTOMER REVIEW"}
        ],
    }

    sentiment_summary = {
        "total_reviews": 4,
        "analyzed_reviews": 4,
        "pending_reviews": 0,
        "sentiment_distribution": [],
        "aspect_summary": [],
        "recent_analyses": [
            {"review_text": "PRIVATE SENTIMENT REVIEW"}
        ],
    }

    availability_summary = {
        "catalogue_product_count": 1,
        "product_day_slots": 90,
        "evidence_product_days": 90,
        "unknown_product_days": 0,
        "partial_observation_product_days": 0,
    }

    readiness = {
        "sales_coverage": {"is_complete": True},
        "catalogue_product_count": 1,
        "stale_inventory_product_count": 0,
        "availability_summary": availability_summary,
        "observed_product_sales_forecast_ready": True,
        "blockers": [],
    }

    forecast_result = {
        "generated_at": EVALUATED_AT,
        "lookback_days": 90,
        "horizon_days": 7,
        "forecast_status": "ready",
        "revenue_forecast": None,
        "observed_sales_forecasts": [],
        "product_forecasts_truncated": False,
        "readiness": readiness,
    }

    def fake_sales(received_db, **kwargs):
        calls["sales"] = (received_db, kwargs)
        return sales_summary

    def fake_inventory(received_db, **kwargs):
        calls["inventory"] = (received_db, kwargs)
        return inventory_summary

    def fake_customer(received_db, **kwargs):
        calls["customer"] = (received_db, kwargs)
        return customer_summary

    def fake_sentiment(received_db, **kwargs):
        calls["sentiment"] = (received_db, kwargs)
        return sentiment_summary

    def fake_forecast(received_db, **kwargs):
        calls["forecast"] = (received_db, kwargs)
        return forecast_result

    monkeypatch.setattr(
        decision_context, "get_sales_summary", fake_sales
    )
    monkeypatch.setattr(
        decision_context, "get_inventory_summary", fake_inventory
    )
    monkeypatch.setattr(
        decision_context,
        "get_customer_intelligence_summary",
        fake_customer,
    )
    monkeypatch.setattr(
        decision_context, "get_sentiment_summary", fake_sentiment
    )
    monkeypatch.setattr(
        decision_context, "get_predictive_forecast", fake_forecast
    )

    market_summary = {
        "coverage": {
            "total_active_mappings": 1,
            "analyzed_active_mappings": 1,
            "mappings_with_verified_observation": 1,
            "mappings_with_current_comparable_price": 1,
            "mappings_truncated": False,
        },
        "product_opportunities": [],
    }

    def fake_market(received_db, **kwargs):
        calls["market"] = (received_db, kwargs)
        return market_summary

    monkeypatch.setattr(
        decision_context, "get_market_advanced_insights", fake_market
    )

    context = decision_context.build_decision_context(
        db,
        business=business,
        lookback_days=90,
        forecast_horizon_days=7,
        evaluated_at=EVALUATED_AT,
    )

    local_today = EVALUATED_AT.astimezone(
        ZoneInfo("Asia/Kolkata")
    ).date()
    expected_end = local_today - timedelta(days=1)
    expected_start = expected_end - timedelta(days=89)

    assert context["business_id"] == BUSINESS_ID
    assert context["business_name"] == "DAJIS Test Store"
    assert context["business_type"] == "supermarket"

    assert context["generated_at"] == EVALUATED_AT
    assert context["period"]["timezone"] == "Asia/Kolkata"
    assert context["period"]["start_date"] == expected_start
    assert context["period"]["end_date"] == expected_end
    assert context["period"]["lookback_days"] == 90

    assert expected_end == date(2026, 12, 17)
    assert expected_start == date(2026, 9, 19)

    # Every analytics service receives the same database session.
    assert all(entry[0] is db for entry in calls.values())

    sales_args = calls["sales"][1]
    assert sales_args["business_id"] == BUSINESS_ID
    assert sales_args["business_timezone"] == "Asia/Kolkata"
    assert sales_args["start_date"] == expected_start
    assert sales_args["end_date"] == expected_end
    assert sales_args["top_products_limit"] == 10
    assert sales_args["recent_limit"] == 0

    inventory_args = calls["inventory"][1]
    assert inventory_args == {
        "business_id": BUSINESS_ID,
        "product_limit": 50,
    }

    customer_args = calls["customer"][1]
    assert customer_args["business_id"] == BUSINESS_ID
    assert customer_args["business_timezone"] == "Asia/Kolkata"
    assert customer_args["start_date"] == expected_start
    assert customer_args["end_date"] == expected_end
    assert customer_args["recent_limit"] == 0

    assert calls["sentiment"][1] == {
        "business_id": BUSINESS_ID,
    }

    forecast_args = calls["forecast"][1]
    assert forecast_args["business_id"] == BUSINESS_ID
    assert forecast_args["business_timezone"] == "Asia/Kolkata"
    assert forecast_args["lookback_days"] == 90
    assert forecast_args["horizon_days"] == 7
    assert forecast_args["product_limit"] == 20
    assert forecast_args["evaluated_at"] == EVALUATED_AT

    market_args = calls["market"][1]
    assert market_args == {
        "business_id": BUSINESS_ID,
        "window_days": 90,
        "evaluated_at": EVALUATED_AT,
    }

    # Private detail returned by lower-level services must not escape.
    serialized_context = repr(context)

    assert "PRIVATE-TRANSACTION-123" not in serialized_context
    assert "PRIVATE CUSTOMER REVIEW" not in serialized_context
    assert "PRIVATE SENTIMENT REVIEW" not in serialized_context

    assert "recent_transactions" not in context["sales"]
    assert "recent_reviews" not in context["customer"]
    assert "recent_analyses" not in context["sentiment"]

    assert context["sentiment"]["analysis_scope"] == (
        "all_available_history"
    )

    assert context["data_quality"]["customer"]["status"] == "partial"
    assert context["data_quality"]["inventory"]["status"] == "unknown"
    assert context["data_quality"]["overall_status"] == "limited"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (
            {"lookback_days": 27},
            "lookback_days must be between 28 and 365.",
        ),
        (
            {"lookback_days": 366},
            "lookback_days must be between 28 and 365.",
        ),
        (
            {"forecast_horizon_days": 0},
            "forecast_horizon_days must be between 1 and 28.",
        ),
        (
            {"forecast_horizon_days": 29},
            "forecast_horizon_days must be between 1 and 28.",
        ),
    ],
)
def test_build_context_rejects_invalid_period_parameters(
    kwargs, message, monkeypatch
):
    def unexpected_call(*args, **kwargs):
        pytest.fail("Analytics services must not run for invalid parameters.")

    monkeypatch.setattr(
        decision_context, "get_sales_summary", unexpected_call
    )

    business = SimpleNamespace(
        id=BUSINESS_ID,
        name="Test Store",
        business_type="supermarket",
        timezone="Asia/Kolkata",
    )

    with pytest.raises(ValueError, match=message):
        decision_context.build_decision_context(
            object(),
            business=business,
            **kwargs,
        )


def test_build_context_rejects_missing_business_timezone(monkeypatch):
    def unexpected_call(*args, **kwargs):
        pytest.fail("Analytics services must not run without a timezone.")

    monkeypatch.setattr(
        decision_context, "get_sales_summary", unexpected_call
    )

    business = SimpleNamespace(
        id=BUSINESS_ID,
        name="Test Store",
        business_type="supermarket",
        timezone="",
    )

    with pytest.raises(ValueError, match="business timezone is required"):
        decision_context.build_decision_context(
            object(),
            business=business,
        )


def test_build_context_rejects_unknown_business_timezone(monkeypatch):
    def unexpected_call(*args, **kwargs):
        pytest.fail("Analytics services must not run with an invalid timezone.")

    monkeypatch.setattr(
        decision_context, "get_sales_summary", unexpected_call
    )

    business = SimpleNamespace(
        id=BUSINESS_ID,
        name="Test Store",
        business_type="supermarket",
        timezone="Invalid/BusinessTimezone",
    )

    with pytest.raises(ZoneInfoNotFoundError):
        decision_context.build_decision_context(
            object(),
            business=business,
        )


def test_build_context_rejects_naive_evaluation_timestamp(monkeypatch):
    def unexpected_call(*args, **kwargs):
        pytest.fail("Analytics services must not run with a naive timestamp.")

    monkeypatch.setattr(
        decision_context, "get_sales_summary", unexpected_call
    )

    business = SimpleNamespace(
        id=BUSINESS_ID,
        name="Test Store",
        business_type="supermarket",
        timezone="Asia/Kolkata",
    )

    naive_timestamp = datetime(2026, 12, 18, 10, 0)

    with pytest.raises(
        ValueError,
        match="evaluated_at must be timezone-aware",
    ):
        decision_context.build_decision_context(
            object(),
            business=business,
            evaluated_at=naive_timestamp,
        )
