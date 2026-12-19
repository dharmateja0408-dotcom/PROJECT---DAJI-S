from copy import deepcopy
from datetime import date, datetime, timezone
from uuid import uuid4

from app.services.decision_rules import generate_decision_recommendations
from app.services.decision_validation import validate_and_prioritize_recommendations


def _context():
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    return {
        "business_id": uuid4(),
        "business_name": "Market Rules Test Store",
        "generated_at": now,
        "period": {
            "timezone": "UTC",
            "start_date": date(2026, 9, 20),
            "end_date": date(2026, 12, 18),
        },
        "inventory": {"products": [], "products_without_snapshot": 0, "products_truncated": False},
        "predictive": {"readiness": {"stale_inventory_product_count": 0, "sales_coverage": {"is_complete": True, "missing_ranges": [], "timezone_mismatch_count": 0, "active_declaration_count": 1}}},
        "availability": {"products": [], "products_truncated": 0},
        "data_quality": {"availability": {"status": "no_data"}, "customer": {"status": "no_data"}},
        "sales": {"transaction_count": 1},
        "sentiment": {"analyzed_reviews": 0, "pending_reviews": 0, "aspect_summary": []},
        "market": {
            "product_opportunities": [{
                "local_sku": "COFFEE-250",
                "product_name": "Ground Coffee 250 g",
                "local_selling_price": "220.00",
                "currency_code": "INR",
                "price_unit": "pack",
                "comparable_competitor_count": 3,
                "median_competitor_price": "200.00",
                "minimum_competitor_price": "190.00",
                "maximum_competitor_price": "210.00",
                "local_minus_median_amount": "20.00",
                "local_minus_median_percent": "10.00",
                "signal": "local_price_above_competitor_median",
            }]
        },
    }


def test_market_price_position_generates_validated_descriptive_recommendation():
    context = _context()
    draft = generate_decision_recommendations(context)
    result = validate_and_prioritize_recommendations(context, draft)

    assert result["recommendation_count"] == 1
    recommendation = result["recommendations"][0]
    assert recommendation["rule_id"] == "MKT-001"
    assert recommendation["category"] == "market"
    assert recommendation["evidence"][0]["source"] == "market"
    assert result["validation"]["status"] == "passed"


def test_market_recommendation_is_suppressed_when_evidence_is_tampered():
    context = _context()
    draft = generate_decision_recommendations(context)
    tampered = deepcopy(draft)
    tampered["recommendations"][0]["evidence"][0]["observed_value"] = "99% above competitor median across 99 competitors"

    result = validate_and_prioritize_recommendations(context, tampered)

    assert result["recommendation_count"] == 0
    assert result["validation"]["suppressed_count"] == 1
