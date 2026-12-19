import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import delete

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


def market_analytics_url(business_id: str, resource: str) -> str:
    return f"/api/v1/businesses/{business_id}/market/analytics/{resource}"


def seed_price_intelligence_records(context):
    business_id = uuid.UUID(context["business"]["id"])
    owner_id = uuid.UUID(context["members"]["owner"]["id"])
    manager_id = uuid.UUID(context["members"]["manager"]["id"])
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        batch = ImportBatch(
            business_id=business_id,
            uploaded_by_user_id=owner_id,
            dataset_type="products",
            original_filename="market-analytics-products.csv",
            storage_key=f"market-analytics/{uuid.uuid4().hex}.csv",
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
            sku="M72-COFFEE-250",
            product_name="Ground Coffee 250 g",
            category="Beverages",
            unit="pack",
            selling_price=Decimal("200.00"),
            cost_price=Decimal("130.00"),
        )
        competitor = MarketCompetitor(
            business_id=business_id,
            name="Neighbourhood Market",
            normalized_name="neighbourhood market",
            country_code="IN",
            created_by_user_id=owner_id,
        )
        source = MarketDataSource(
            business_id=business_id,
            name="Manual shelf observation",
            normalized_name="manual shelf observation",
            source_type="manual",
            created_by_user_id=owner_id,
        )
        db.add_all([product, competitor, source])
        db.flush()

        mappings = []
        for competitor_sku in (
            "NBR-COF-INR",
            "NBR-COF-USD",
            "NBR-COF-EACH",
            "NBR-COF-UNVERIFIED",
            "NBR-COF-STALE",
        ):
            mapping = CompetitorProductMapping(
                business_id=business_id,
                competitor_id=competitor.id,
                local_sku=product.sku,
                competitor_sku=competitor_sku,
                competitor_product_name="Ground Coffee 250 g",
                match_method="manual",
                created_by_user_id=owner_id,
            )
            db.add(mapping)
            mappings.append(mapping)
        db.flush()

        records = [
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[0].id,
                observed_at=now - timedelta(days=2),
                observed_price=Decimal("220.00"),
                currency_code="INR",
                price_unit="pack",
                is_promotion=False,
                verification_status="verified",
                verified_by_user_id=manager_id,
                verified_at=now - timedelta(days=2),
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[0].id,
                observed_at=now - timedelta(days=1),
                observed_price=Decimal("180.00"),
                currency_code="INR",
                price_unit="pack",
                is_promotion=True,
                promotion_description="Recorded weekend promotion",
                verification_status="verified",
                verified_by_user_id=manager_id,
                verified_at=now - timedelta(days=1),
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[0].id,
                observed_at=now,
                observed_price=Decimal("150.00"),
                currency_code="INR",
                price_unit="pack",
                is_promotion=False,
                verification_status="unverified",
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[0].id,
                observed_at=now - timedelta(hours=1),
                observed_price=Decimal("175.00"),
                currency_code="INR",
                price_unit="pack",
                is_promotion=False,
                verification_status="rejected",
                verified_by_user_id=manager_id,
                verified_at=now - timedelta(hours=1),
                verification_note="Could not confirm the shelf label",
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[1].id,
                observed_at=now - timedelta(hours=12),
                observed_price=Decimal("1.50"),
                currency_code="USD",
                price_unit="pack",
                verification_status="verified",
                verified_by_user_id=manager_id,
                verified_at=now - timedelta(hours=12),
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[2].id,
                observed_at=now - timedelta(hours=10),
                observed_price=Decimal("190.00"),
                currency_code="INR",
                price_unit="each",
                verification_status="verified",
                verified_by_user_id=manager_id,
                verified_at=now - timedelta(hours=10),
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[3].id,
                observed_at=now - timedelta(minutes=30),
                observed_price=Decimal("160.00"),
                currency_code="INR",
                price_unit="pack",
                verification_status="unverified",
                created_by_user_id=owner_id,
            ),
            MarketObservation(
                business_id=business_id,
                competitor_id=competitor.id,
                source_id=source.id,
                mapping_id=mappings[4].id,
                observed_at=now - timedelta(days=10),
                observed_price=Decimal("210.00"),
                currency_code="INR",
                price_unit="pack",
                verification_status="verified",
                verified_by_user_id=manager_id,
                verified_at=now - timedelta(days=10),
                created_by_user_id=owner_id,
            ),
        ]
        db.add_all(records)
        db.commit()
        return {
            "mapping_ids": [str(item.id) for item in mappings],
            "competitor_id": str(competitor.id),
            "source_id": str(source.id),
            "sku": product.sku,
        }


def test_price_comparison_uses_latest_verified_observation_only(decision_api_context):
    seeded = seed_price_intelligence_records(decision_api_context)
    business_id = decision_api_context["business"]["id"]

    response = client.get(
        market_analytics_url(business_id, "price-comparison"),
        headers=decision_api_context["members"]["viewer"]["headers"],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["local_currency_code"] == "INR"
    assert payload["total_mappings"] == 5

    rows = {item["mapping_id"]: item for item in payload["items"]}
    comparable = rows[seeded["mapping_ids"][0]]
    assert comparable["comparison_status"] == "comparable"
    assert comparable["competitor_price"] == "180.00"
    assert comparable["price_position"] == "competitor_cheaper"
    assert comparable["price_difference_amount"] == "-20.00"
    assert comparable["price_difference_percent"] == "-10.00"
    assert comparable["verified_observation_count"] == 2
    assert comparable["unverified_observation_count"] == 1
    assert comparable["rejected_observation_count"] == 1
    assert comparable["is_promotion"] is True

    currency_mismatch = rows[seeded["mapping_ids"][1]]
    assert currency_mismatch["comparison_status"] == "currency_mismatch"
    assert currency_mismatch["price_difference_amount"] is None

    unit_mismatch = rows[seeded["mapping_ids"][2]]
    assert unit_mismatch["comparison_status"] == "unit_mismatch"
    assert unit_mismatch["price_difference_percent"] is None

    no_verified = rows[seeded["mapping_ids"][3]]
    assert no_verified["comparison_status"] == "no_verified_observation"
    assert no_verified["competitor_price"] is None

    stale = rows[seeded["mapping_ids"][4]]
    assert stale["comparison_status"] == "comparable"
    assert stale["is_stale"] is True


def test_price_history_returns_only_verified_observations_in_time_order(decision_api_context):
    seeded = seed_price_intelligence_records(decision_api_context)
    business_id = decision_api_context["business"]["id"]

    response = client.get(
        market_analytics_url(business_id, "price-history"),
        headers=decision_api_context["members"]["analyst"]["headers"],
        params={"mapping_id": seeded["mapping_ids"][0]},
    )
    assert response.status_code == 200, response.text
    observations = response.json()["observations"]
    assert len(observations) == 2
    assert [item["observed_price"] for item in observations] == ["220.00", "180.00"]


def test_promotions_excludes_unverified_market_observations(decision_api_context):
    seeded = seed_price_intelligence_records(decision_api_context)
    business_id = decision_api_context["business"]["id"]

    response = client.get(
        market_analytics_url(business_id, "promotions"),
        headers=decision_api_context["members"]["viewer"]["headers"],
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["promotion_description"] == "Recorded weekend promotion"


def test_market_analytics_is_business_scoped(decision_api_context):
    business_id = decision_api_context["business"]["id"]
    outsider_headers = decision_api_context["outsider"]["headers"]

    for resource in ("price-comparison", "promotions"):
        response = client.get(
            market_analytics_url(business_id, resource),
            headers=outsider_headers,
        )
        assert response.status_code == 404

    history = client.get(
        market_analytics_url(business_id, "price-history"),
        headers=outsider_headers,
        params={"mapping_id": str(uuid.uuid4())},
    )
    assert history.status_code == 404
