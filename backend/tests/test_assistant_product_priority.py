from app.services.assistant import _build_product_attention_summary


def test_business_level_data_gaps_do_not_create_product_risks():
    context = {
        "inventory": {"products": [
            {"sku": "RICE", "product_name": "Rice", "stock_status": "healthy", "quantity_on_hand": "20", "reorder_level": "5"},
            {"sku": "OIL", "product_name": "Oil", "stock_status": "healthy", "quantity_on_hand": "12", "reorder_level": "4"},
        ]},
        "availability": {"products": []},
        "data_quality": {"overall_status": "limited"},
    }
    recommendations = {"recommendations": []}

    result = _build_product_attention_summary(context, recommendations)

    assert result["status"] == "no_verified_product_specific_operational_risk"
    assert result["current_inventory_risks"] == []
    assert result["historical_availability_signals"] == []


def test_current_inventory_risk_is_identified_by_sku():
    context = {
        "inventory": {"products": [
            {"sku": "RICE", "product_name": "Rice", "stock_status": "healthy"},
            {"sku": "OIL", "product_name": "Oil", "stock_status": "low_stock", "quantity_on_hand": "2", "reorder_level": "5"},
        ]},
        "availability": {"products": []},
    }

    result = _build_product_attention_summary(context, {"recommendations": []})

    assert result["status"] == "product_specific_signals_found"
    assert [row["sku"] for row in result["current_inventory_risks"]] == ["OIL"]


def test_historical_stockouts_and_market_signals_stay_separate():
    context = {
        "inventory": {"products": [{"sku": "RICE", "product_name": "Rice", "stock_status": "healthy"}]},
        "availability": {"products": [{"sku": "RICE", "product_name": "Rice", "full_stockout_days": 2, "complete_observation_days": 20}]},
    }
    recommendations = {"recommendations": [
        {"rule_id": "MKT-001", "category": "market", "priority": "low", "title": "Review price position", "summary": "Descriptive comparison", "affected_products": [{"sku": "RICE"}]},
    ]}

    result = _build_product_attention_summary(context, recommendations)

    assert result["historical_availability_signals"][0]["full_stockout_days"] == 2
    assert result["current_inventory_risks"] == []
    assert result["descriptive_market_position_signals"][0]["rule_id"] == "MKT-001"
    assert result["validated_operational_recommendations"] == []

def test_historical_availability_gaps_are_explicitly_reported():
    context = {
        "inventory": {"products": []},
        "availability": {
            "catalogue_product_count": 3,
            "product_day_slots": 270,
            "evidence_product_days": 80,
            "complete_observation_product_days": 70,
            "partial_observation_product_days": 10,
            "unknown_product_days": 190,
            "full_stockout_product_days": 0,
            "products_truncated": 0,
            "products": [],
        },
    }

    result = _build_product_attention_summary(context, {"recommendations": []})

    coverage = result["historical_availability_coverage"]
    assert coverage["status"] == "partial"
    assert coverage["unknown_product_days"] == 190
    assert coverage["partial_observation_product_days"] == 10
    assert coverage["full_stockout_product_days"] == 0


def test_complete_availability_coverage_is_distinguished_from_missing_evidence():
    context = {
        "inventory": {"products": []},
        "availability": {
            "catalogue_product_count": 2,
            "product_day_slots": 180,
            "evidence_product_days": 180,
            "complete_observation_product_days": 180,
            "partial_observation_product_days": 0,
            "unknown_product_days": 0,
            "full_stockout_product_days": 0,
            "products_truncated": 0,
            "products": [],
        },
    }

    result = _build_product_attention_summary(context, {"recommendations": []})

    assert result["historical_availability_coverage"]["status"] == "complete"
