from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest

from app.services.decision_rules import generate_decision_recommendations
from app.services.decision_validation import (
    validate_and_prioritize_recommendations,
)
from test_decision_rules import base_context, inventory_product


def generated(context):
    return generate_decision_recommendations(context)


def test_valid_inventory_recommendation_passes_validation():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    source = generated(context)
    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendation_count"] == 1
    assert result["validation"]["status"] == "passed"
    assert result["validation"]["validated_count"] == 1
    assert result["recommendations"][0]["rule_id"] == "INV-001"


def test_changed_inventory_snapshot_suppresses_old_recommendation():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    source = generated(context)

    # Simulate evidence becoming stale between generation and validation.
    context["inventory"]["products"][0]["snapshot_date"] = date(2026, 12, 1)

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1
    assert result["validation"]["status"] == "passed_with_suppressions"


def test_tampered_evidence_value_is_suppressed():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    source = generated(context)
    source["recommendations"][0]["evidence"][0]["observed_value"] = "50"

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_wrong_priority_is_suppressed():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    source = generated(context)
    source["recommendations"][0]["priority"] = "low"

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_missing_evidence_is_suppressed():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    source = generated(context)
    source["recommendations"][0]["evidence"] = []

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_wrong_business_identity_is_rejected():
    context = base_context()
    source = generated(context)
    source["business_id"] = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"

    with pytest.raises(ValueError, match="business"):
        validate_and_prioritize_recommendations(context, source)


def test_duplicate_recommendations_are_removed():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]

    source = generated(context)
    source["recommendations"].append(
        deepcopy(source["recommendations"][0])
    )
    source["recommendation_count"] += 1

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendation_count"] == 1
    assert result["validation"]["input_count"] == 2
    assert result["validation"]["validated_count"] == 1
    assert result["validation"]["duplicate_count"] == 1


def test_missing_inventory_count_must_match_source():
    context = base_context()
    context["inventory"]["products_without_snapshot"] = 4

    source = generated(context)
    context["inventory"]["products_without_snapshot"] = 0

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_sales_recommendation_is_revalidated_against_coverage():
    context = base_context()
    context["predictive"]["readiness"]["sales_coverage"]["is_complete"] = False

    source = generated(context)
    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendation_count"] == 1
    assert result["recommendations"][0]["rule_id"] == "SAL-001"

    context["predictive"]["readiness"]["sales_coverage"]["is_complete"] = True
    suppressed = validate_and_prioritize_recommendations(context, source)

    assert suppressed["recommendations"] == []
    assert suppressed["validation"]["suppressed_count"] == 1


def test_availability_stockout_requires_matching_complete_evidence():
    context = base_context()
    context["data_quality"]["availability"]["status"] = "partial"
    context["availability"]["products"] = [{
        "sku": "SKU-AVL",
        "product_name": "Availability Product",
        "complete_observation_days": 3,
        "full_stockout_days": 2,
    }]

    # Build a real M6.2 recommendation.
    from app.services.decision_rules import generate_decision_recommendations

    # Use an explicit valid recommendation through the rules engine fixture.
    context["availability"]["products"] = [{
        "sku": "SKU-AVL",
        "product_name": "Availability Product",
        "complete_observation_days": 3,
        "full_stockout_days": 2,
    }]
    source = generate_decision_recommendations(context)

    context["availability"]["products"][0]["complete_observation_days"] = 1
    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_truncation_and_pending_sentiment_are_reported_as_warnings():
    context = base_context()
    context["inventory"]["products_truncated"] = True
    context["availability"]["products_truncated"] = 2
    context["sentiment"]["pending_reviews"] = 3

    source = generated(context)
    result = validate_and_prioritize_recommendations(context, source)

    warnings = " ".join(result["validation"]["warnings"])
    assert "Inventory product details are truncated" in warnings
    assert "Availability product details are truncated" in warnings
    assert "3 reviews are pending" in warnings


def test_empty_recommendation_result_is_valid():
    context = base_context()
    source = generated(context)

    result = validate_and_prioritize_recommendations(context, source)

    assert result["recommendation_count"] == 0
    assert result["validation"]["status"] == "no_recommendations"
    assert result["validation"]["validated_count"] == 0


def test_validation_does_not_mutate_original_inputs():
    context = base_context()
    context["inventory"]["products"] = [inventory_product()]
    source = generated(context)

    before_context = deepcopy(context)
    before_source = deepcopy(source)

    validate_and_prioritize_recommendations(context, source)

    assert context == before_context
    assert source == before_source



def test_low_stock_reorder_evidence_must_match_exact_source_value():
    context = base_context()
    context["inventory"]["products"] = [inventory_product(
        quantity=Decimal("5"), reorder_level=Decimal("5"), status="low_stock"
    )]
    source = generated(context)
    source["recommendations"][0]["evidence"][1]["observed_value"] = "500"
    result = validate_and_prioritize_recommendations(context, source)
    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_sales_coverage_evidence_counts_must_match_source():
    context = base_context()
    context["predictive"]["readiness"]["sales_coverage"].update({
        "is_complete": False,
        "missing_ranges": [{"start_date": date(2026, 10, 1), "end_date": date(2026, 10, 5)}],
        "timezone_mismatch_count": 1,
    })
    source = generated(context)
    source["recommendations"][0]["evidence"][0]["observed_value"] = (
        "incomplete; missing_ranges=99; timezone_mismatches=1; active_declarations=1"
    )
    result = validate_and_prioritize_recommendations(context, source)
    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1


def test_sentiment_evidence_counts_must_match_source():
    context = base_context()
    context["sentiment"].update({
        "analyzed_reviews": 10,
        "aspect_summary": [{"aspect": "Checkout", "mention_count": 6,
                            "positive_count": 1, "neutral_count": 1,
                            "negative_count": 4}],
    })
    source = generated(context)
    recommendation = next(item for item in source["recommendations"] if item["rule_id"] == "CUS-001")
    recommendation["evidence"][0]["observed_value"] = "1 negative classifications out of 6 mentions"
    result = validate_and_prioritize_recommendations(context, source)
    assert not any(item["rule_id"] == "CUS-001" for item in result["recommendations"])


def test_availability_evidence_observation_count_must_match_source():
    context = base_context()
    context["data_quality"]["availability"]["status"] = "partial"
    context["availability"]["products"] = [{
        "sku": "SKU-AVL", "product_name": "Availability Product",
        "complete_observation_days": 3, "full_stockout_days": 2,
    }]
    source = generated(context)
    source["recommendations"][0]["evidence"][0]["observed_value"] = (
        "2 confirmed full-stockout days across 300 complete observation days"
    )
    result = validate_and_prioritize_recommendations(context, source)
    assert result["recommendations"] == []
    assert result["validation"]["suppressed_count"] == 1
