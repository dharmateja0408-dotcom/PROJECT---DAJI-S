from copy import deepcopy
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from app.services.decision_rules import (
    INVENTORY_FRESHNESS_DAYS,
    generate_decision_recommendations,
)


BUSINESS_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
GENERATED_AT = datetime(
    2026, 12, 19, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata")
)


def base_context():
    return {
        "business_id": BUSINESS_ID,
        "business_name": "DAJIS Test Store",
        "generated_at": GENERATED_AT,
        "business_type": "supermarket",
        "period": {
            "start_date": date(2026, 9, 20),
            "end_date": date(2026, 12, 18),
            "timezone": "Asia/Kolkata",
            "lookback_days": 90,
        },
        "sales": {
            "transaction_count": 10,
            "total_revenue": Decimal("1000.00"),
        },
        "inventory": {
            "product_count": 0,
            "products_without_snapshot": 0,
            "products_truncated": False,
            "products": [],
        },
        "availability": {
            "products_truncated": 0,
            "products": [],
        },
        "sentiment": {
            "analysis_scope": "all_available_history",
            "total_reviews": 0,
            "analyzed_reviews": 0,
            "pending_reviews": 0,
            "aspect_summary": [],
        },
        "predictive": {
            "forecast_status": "insufficient_data",
            "readiness": {
                "sales_coverage": {
                    "is_complete": True,
                    "active_declaration_count": 1,
                    "timezone_mismatch_count": 0,
                    "missing_ranges": [],
                },
                "stale_inventory_product_count": 0,
            },
        },
        "data_quality": {
            "availability": {"status": "unknown"},
            "customer": {"status": "partial"},
        },
    }


def inventory_product(
    sku="SKU-001",
    *,
    snapshot_date=date(2026, 12, 18),
    quantity=Decimal("0"),
    reorder_level=Decimal("5"),
    status="out_of_stock",
):
    return {
        "sku": sku,
        "product_name": f"Product {sku}",
        "snapshot_date": snapshot_date,
        "quantity_on_hand": quantity,
        "reorder_level": reorder_level,
        "stock_status": status,
    }


def rule_ids(result):
    return [item["rule_id"] for item in result["recommendations"]]


def test_fresh_out_of_stock_product_creates_high_priority_recommendation():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["INV-001"]
    recommendation = result["recommendations"][0]
    assert recommendation["priority"] == "high"
    assert recommendation["affected_products"][0]["sku"] == "SKU-001"
    assert recommendation["evidence"][0]["observed_value"] == "0"


def test_fresh_low_stock_product_creates_medium_recommendation():
    context = base_context()
    context["inventory"]["products"] = [
        inventory_product(
            quantity=Decimal("5"),
            reorder_level=Decimal("5"),
            status="low_stock",
        )
    ]

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["INV-002"]
    assert result["recommendations"][0]["priority"] == "medium"


def test_exact_seven_day_snapshot_is_fresh():
    context = base_context()
    snapshot = date(2026, 12, 19) - __import__("datetime").timedelta(
        days=INVENTORY_FRESHNESS_DAYS
    )
    context["inventory"]["products"] = [
        inventory_product(snapshot_date=snapshot)
    ]

    result = generate_decision_recommendations(context)

    assert "INV-001" in rule_ids(result)


def test_stale_out_of_stock_snapshot_is_suppressed():
    context = base_context()
    context["inventory"]["products"] = [
        inventory_product(snapshot_date=date(2026, 12, 11))
    ]
    context["predictive"]["readiness"][
        "stale_inventory_product_count"
    ] = 1

    result = generate_decision_recommendations(context)

    assert "INV-001" not in rule_ids(result)
    assert "INV-003" in rule_ids(result)


def test_future_inventory_snapshot_is_suppressed():
    context = base_context()
    context["inventory"]["products"] = [
        inventory_product(snapshot_date=date(2026, 12, 20))
    ]

    result = generate_decision_recommendations(context)

    assert "INV-001" not in rule_ids(result)


def test_low_stock_without_reorder_level_is_suppressed():
    context = base_context()
    context["inventory"]["products"] = [
        inventory_product(
            quantity=Decimal("2"),
            reorder_level=None,
            status="reorder_level_unset",
        )
    ]

    result = generate_decision_recommendations(context)

    assert "INV-002" not in rule_ids(result)


def test_stale_inventory_aggregate_creates_refresh_recommendation():
    context = base_context()
    context["predictive"]["readiness"][
        "stale_inventory_product_count"
    ] = 3

    result = generate_decision_recommendations(context)

    recommendation = next(
        item for item in result["recommendations"]
        if item["rule_id"] == "INV-003"
    )
    assert "3 products" in recommendation["summary"]
    assert recommendation["affected_products"] == []


def test_missing_inventory_snapshot_is_not_reported_as_stockout():
    context = base_context()
    context["inventory"]["products_without_snapshot"] = 4

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["INV-004"]
    assert "unknown" in result["recommendations"][0]["limitations"][0]


def test_only_confirmed_full_stockout_days_create_availability_rule():
    context = base_context()
    context["data_quality"]["availability"]["status"] = "partial"
    context["availability"]["products"] = [
        {
            "sku": "SKU-AVL",
            "product_name": "Availability Product",
            "evidence_days": 5,
            "complete_observation_days": 3,
            "partial_observation_days": 2,
            "full_stockout_days": 2,
            "partial_stockout_days": 1,
            "unknown_calendar_days": 85,
        }
    ]

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["AVL-001"]
    recommendation = result["recommendations"][0]
    assert recommendation["affected_products"][0]["full_stockout_days"] == 2
    assert "historical" in recommendation["limitations"][0]


def test_partial_or_unknown_availability_does_not_create_stockout_rule():
    context = base_context()
    context["data_quality"]["availability"]["status"] = "partial"
    context["availability"]["products"] = [
        {
            "sku": "SKU-PARTIAL",
            "product_name": "Partial Product",
            "complete_observation_days": 0,
            "partial_observation_days": 5,
            "full_stockout_days": 0,
            "partial_stockout_days": 3,
        }
    ]

    result = generate_decision_recommendations(context)

    assert "AVL-001" not in rule_ids(result)


def test_unknown_availability_quality_suppresses_availability_rule():
    context = base_context()
    context["availability"]["products"] = [
        {
            "sku": "SKU-UNKNOWN",
            "product_name": "Unknown Product",
            "complete_observation_days": 2,
            "full_stockout_days": 2,
        }
    ]

    result = generate_decision_recommendations(context)

    assert "AVL-001" not in rule_ids(result)


def test_truncated_availability_rows_include_limitation():
    context = base_context()
    context["data_quality"]["availability"]["status"] = "partial"
    context["availability"]["products_truncated"] = 3
    context["availability"]["products"] = [
        {
            "sku": "SKU-AVL",
            "product_name": "Availability Product",
            "complete_observation_days": 2,
            "full_stockout_days": 1,
        }
    ]

    result = generate_decision_recommendations(context)
    recommendation = result["recommendations"][0]

    assert recommendation["rule_id"] == "AVL-001"
    assert any("truncated" in item for item in recommendation["limitations"])


def test_incomplete_sales_coverage_creates_coverage_recommendation():
    context = base_context()
    context["predictive"]["readiness"]["sales_coverage"].update({
        "is_complete": False,
        "missing_ranges": [
            {"start_date": date(2026, 10, 1), "end_date": date(2026, 10, 5)}
        ],
        "timezone_mismatch_count": 1,
    })
    context["sales"]["transaction_count"] = 0

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["SAL-001"]
    assert "SAL-002" not in rule_ids(result)


def test_complete_coverage_with_zero_transactions_creates_verification_rule():
    context = base_context()
    context["sales"]["transaction_count"] = 0

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["SAL-002"]


def test_negative_persisted_sentiment_aspect_creates_low_priority_signal():
    context = base_context()
    context["sentiment"].update({
        "analyzed_reviews": 10,
        "pending_reviews": 2,
        "aspect_summary": [
            {
                "aspect": "Checkout",
                "mention_count": 6,
                "positive_count": 1,
                "neutral_count": 1,
                "negative_count": 4,
            }
        ],
    })

    result = generate_decision_recommendations(context)

    assert rule_ids(result) == ["CUS-001"]
    recommendation = result["recommendations"][0]
    assert recommendation["priority"] == "low"
    assert recommendation["evidence"][0]["scope"] == (
        "all_available_history"
    )
    assert any("pending" in item for item in recommendation["limitations"])


def test_positive_only_sentiment_does_not_create_negative_signal():
    context = base_context()
    context["sentiment"].update({
        "analyzed_reviews": 5,
        "aspect_summary": [
            {
                "aspect": "Checkout",
                "mention_count": 5,
                "positive_count": 5,
                "neutral_count": 0,
                "negative_count": 0,
            }
        ],
    })

    result = generate_decision_recommendations(context)

    assert "CUS-001" not in rule_ids(result)


def test_recommendation_ids_are_stable_and_engine_does_not_mutate_context():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]
    before = deepcopy(context)

    first = generate_decision_recommendations(context)
    second = generate_decision_recommendations(context)

    assert first == second
    assert context == before
    assert first["recommendation_count"] == len(first["recommendations"])
    assert first["rule_engine_version"] == "0.1.0"


def test_recommendations_are_sorted_by_priority():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]
    context["predictive"]["readiness"]["stale_inventory_product_count"] = 1
    context["sentiment"].update({
        "analyzed_reviews": 1,
        "aspect_summary": [{
            "aspect": "Service",
            "mention_count": 1,
            "negative_count": 1,
        }],
    })

    result = generate_decision_recommendations(context)

    priorities = [item["priority"] for item in result["recommendations"]]
    assert priorities == sorted(
        priorities,
        key=lambda priority: {"high": 0, "medium": 1, "low": 2}[priority],
    )


def test_naive_generated_timestamp_is_rejected():
    context = base_context()
    context["generated_at"] = datetime(2026, 12, 19, 12, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        generate_decision_recommendations(context)


def test_reversed_decision_period_is_rejected():
    context = base_context()
    context["period"]["start_date"] = date(2026, 12, 19)
    context["period"]["end_date"] = date(2026, 12, 18)

    with pytest.raises(ValueError, match="must not exceed"):
        generate_decision_recommendations(context)



def test_recommendation_id_changes_when_inventory_evidence_occurrence_changes():
    first_context = base_context()
    first_context["inventory"]["products"] = [inventory_product()]
    first = generate_decision_recommendations(first_context)["recommendations"][0]
    second_context = deepcopy(first_context)
    second_context["inventory"]["products"][0]["snapshot_date"] = date(2026, 12, 17)
    second = generate_decision_recommendations(second_context)["recommendations"][0]
    assert first["recommendation_id"] != second["recommendation_id"]


def test_rolling_sales_coverage_id_does_not_change_every_day():
    context = base_context()
    context["predictive"]["readiness"]["sales_coverage"]["is_complete"] = False
    first = generate_decision_recommendations(context)["recommendations"][0]

    next_day = deepcopy(context)
    next_day["generated_at"] += timedelta(days=1)
    next_day["period"]["start_date"] += timedelta(days=1)
    next_day["period"]["end_date"] += timedelta(days=1)
    second = generate_decision_recommendations(next_day)["recommendations"][0]

    assert first["rule_id"] == "SAL-001"
    assert second["rule_id"] == "SAL-001"
    assert first["recommendation_id"] == second["recommendation_id"]
