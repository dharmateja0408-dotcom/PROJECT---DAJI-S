import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.db.models import (
    CompetitorProductMapping,
    ImportBatch,
    MarketCompetitor,
    MarketDataSource,
    MarketObservation,
    Product,
)
from app.db.session import SessionLocal
from app.main import app
from test_decision_context_api import decision_api_context


client = TestClient(app)


def advanced_url(business_id):
    return f"/api/v1/businesses/{business_id}/market/analytics/advanced-insights"


def seed_advanced_market_data(context):
    business_id = uuid.UUID(context["business"]["id"])
    owner_id = uuid.UUID(context["members"]["owner"]["id"])
    manager_id = uuid.UUID(context["members"]["manager"]["id"])
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        batch = ImportBatch(
            business_id=business_id,
            uploaded_by_user_id=owner_id,
            dataset_type="products",
            original_filename="m74-products.csv",
            storage_key=f"m74/{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=uuid.uuid4().hex + uuid.uuid4().hex[:32],
            status="imported",
            total_rows=1,
            valid_rows=1,
            invalid_rows=0,
        )
        db.add(batch)
        db.flush()
        product = Product(
            business_id=business_id,
            import_batch_id=batch.id,
            source_row_number=2,
            sku="M74-COFFEE-250",
            product_name="Ground Coffee 250 g",
            category="Beverages",
            unit="pack",
            selling_price=Decimal("200.00"),
            cost_price=Decimal("130.00"),
        )
        competitor_a = MarketCompetitor(
            business_id=business_id,
            name="Market A",
            normalized_name="market a",
            country_code="IN",
            created_by_user_id=owner_id,
        )
        competitor_b = MarketCompetitor(
            business_id=business_id,
            name="Market B",
            normalized_name="market b",
            country_code="IN",
            created_by_user_id=owner_id,
        )
        competitor_c = MarketCompetitor(
            business_id=business_id,
            name="Market C",
            normalized_name="market c",
            country_code="IN",
            created_by_user_id=owner_id,
        )
        competitor_d = MarketCompetitor(
            business_id=business_id,
            name="Market D",
            normalized_name="market d",
            country_code="IN",
            created_by_user_id=owner_id,
        )
        source = MarketDataSource(
            business_id=business_id,
            name="M7.4 manual observation",
            normalized_name="m74 manual observation",
            source_type="manual",
            created_by_user_id=owner_id,
        )
        db.add_all([product, competitor_a, competitor_b, competitor_c, competitor_d, source])
        db.flush()

        mapping_a = CompetitorProductMapping(
            business_id=business_id, competitor_id=competitor_a.id,
            local_sku=product.sku, competitor_sku="A-COFFEE",
            competitor_product_name="Ground Coffee 250 g", match_method="manual",
            created_by_user_id=owner_id,
        )
        mapping_b = CompetitorProductMapping(
            business_id=business_id, competitor_id=competitor_b.id,
            local_sku=product.sku, competitor_sku="B-COFFEE",
            competitor_product_name="Ground Coffee 250 g", match_method="manual",
            created_by_user_id=owner_id,
        )
        mapping_c = CompetitorProductMapping(
            business_id=business_id, competitor_id=competitor_c.id,
            local_sku=product.sku, competitor_sku="C-COFFEE",
            competitor_product_name="Ground Coffee 250 g", match_method="manual",
            created_by_user_id=owner_id,
        )
        mapping_d = CompetitorProductMapping(
            business_id=business_id, competitor_id=competitor_d.id,
            local_sku=product.sku, competitor_sku="D-COFFEE",
            competitor_product_name="Ground Coffee 250 g", match_method="manual",
            created_by_user_id=owner_id,
        )
        db.add_all([mapping_a, mapping_b, mapping_c, mapping_d])
        db.flush()

        def observation(mapping, days_ago, price, *, promotion=False, status="verified", unit="pack", currency="INR", note=None):
            verified = status in ("verified", "rejected")
            return MarketObservation(
                business_id=business_id,
                competitor_id=mapping.competitor_id,
                source_id=source.id,
                mapping_id=mapping.id,
                observed_at=now - timedelta(days=days_ago),
                observed_price=Decimal(price),
                currency_code=currency,
                price_unit=unit,
                is_promotion=promotion,
                promotion_description="Recorded price promotion" if promotion else None,
                verification_status=status,
                verified_by_user_id=manager_id if verified else None,
                verified_at=now - timedelta(days=days_ago) if verified else None,
                verification_note=note if status == "rejected" else None,
                created_by_user_id=owner_id,
            )

        db.add_all([
            observation(mapping_a, 20, "220.00"),
            observation(mapping_a, 10, "210.00"),
            observation(mapping_a, 2, "180.00", promotion=True),
            observation(mapping_a, 1, "150.00", status="unverified"),
            observation(mapping_a, 1, "155.00", status="rejected", note="Shelf label could not be confirmed"),
            observation(mapping_b, 5, "240.00"),
            observation(mapping_b, 1, "260.00"),
            observation(mapping_c, 30, "205.00"),
            observation(mapping_d, 1, "2.50", currency="USD"),
        ])
        db.commit()
        return {
            "sku": product.sku,
            "mapping_a": str(mapping_a.id),
            "mapping_b": str(mapping_b.id),
            "mapping_c": str(mapping_c.id),
            "mapping_d": str(mapping_d.id),
        }


def test_advanced_insights_calculate_verified_price_movement_and_promotions(decision_api_context):
    seed_advanced_market_data(decision_api_context)
    business_id = decision_api_context["business"]["id"]
    response = client.get(
        advanced_url(business_id),
        headers=decision_api_context["members"]["viewer"]["headers"],
        params={"window_days": 90},
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    movement = next(item for item in payload["price_movements"] if item["competitor_name"] == "Market A")
    assert movement["observation_count"] == 3
    assert movement["first_observed_price"] == "220.00"
    assert movement["latest_observed_price"] == "180.00"
    assert movement["price_direction"] == "decreasing"
    assert movement["promotion_observation_count"] == 1

    pattern = next(item for item in payload["promotion_patterns"] if item["competitor_name"] == "Market A")
    assert pattern["verified_observation_count"] == 3
    assert pattern["promotion_observation_count"] == 1
    assert pattern["promotion_observation_rate_percent"] == "33.33"
    assert pattern["distinct_promotion_dates"] == 1


def test_opportunity_signal_uses_latest_current_comparable_competitor_prices(decision_api_context):
    seed_advanced_market_data(decision_api_context)
    business_id = decision_api_context["business"]["id"]
    response = client.get(advanced_url(business_id), headers=decision_api_context["members"]["owner"]["headers"])
    assert response.status_code == 200, response.text
    payload = response.json()
    opportunity = next(item for item in payload["product_opportunities"] if item["local_sku"] == "M74-COFFEE-250")
    assert opportunity["comparable_competitor_count"] == 2
    assert opportunity["median_competitor_price"] == "220.00"
    assert opportunity["local_minus_median_amount"] == "-20.00"
    assert opportunity["signal"] == "local_price_below_competitor_median"


def test_coverage_distinguishes_stale_incompatible_and_missing_evidence(decision_api_context):
    seed_advanced_market_data(decision_api_context)
    business_id = decision_api_context["business"]["id"]
    response = client.get(advanced_url(business_id), headers=decision_api_context["members"]["owner"]["headers"])
    assert response.status_code == 200, response.text
    coverage = response.json()["coverage"]
    assert coverage["total_active_mappings"] == 4
    assert coverage["mappings_with_verified_observation"] == 4
    assert coverage["mappings_with_current_comparable_price"] == 2
    assert coverage["mappings_with_stale_latest_price"] == 1
    assert coverage["mappings_with_incompatible_latest_price"] == 1
    assert coverage["verified_observations_in_window"] == 7
    assert coverage["unverified_observations_in_window"] == 1
    assert coverage["rejected_observations_in_window"] == 1


def test_advanced_insights_respect_window_and_tenant_permissions(decision_api_context):
    seed_advanced_market_data(decision_api_context)
    business_id = decision_api_context["business"]["id"]
    owner_response = client.get(
        advanced_url(business_id),
        headers=decision_api_context["members"]["owner"]["headers"],
        params={"window_days": 7},
    )
    assert owner_response.status_code == 200, owner_response.text
    assert all(item["observation_count"] <= 2 for item in owner_response.json()["price_movements"])

    outsider_response = client.get(
        advanced_url(business_id),
        headers=decision_api_context["outsider"]["headers"],
    )
    assert outsider_response.status_code == 404


def test_advanced_insights_validate_query_bounds(decision_api_context):
    business_id = decision_api_context["business"]["id"]
    response = client.get(
        advanced_url(business_id),
        headers=decision_api_context["members"]["owner"]["headers"],
        params={"window_days": 2},
    )
    assert response.status_code == 422
