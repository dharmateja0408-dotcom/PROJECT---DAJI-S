from conftest import register_verified
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    InventorySnapshot,
    Product,
    ProductAvailability,
    SalesCoverageDeclaration,
    SalesLineItem,
    User,
)
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)
BUSINESS_ZONE = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def readiness_context():
    user_ids = []
    business_ids = []

    def create_user():
        email = f"readiness-{uuid.uuid4().hex}@example.com"
        password = "SecurePassword123!"

        registration = register_verified(client,
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Predictive Readiness Test User",
                "password": password,
            },
        )
        assert registration.status_code == 201

        user_id = registration.json()["id"]
        user_ids.append(user_id)

        login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200

        return user_id, {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }

    def create_business(headers):
        response = client.post(
            "/api/v1/businesses/",
            headers=headers,
            json={
                "name": f"Readiness Store {uuid.uuid4().hex[:8]}",
                "business_type": "supermarket",
                "timezone": "Asia/Kolkata",
            },
        )
        assert response.status_code == 201

        business = response.json()
        business_ids.append(business["id"])
        return business

    yield {
        "create_user": create_user,
        "create_business": create_business,
    }

    with SessionLocal() as db:
        ids = [uuid.UUID(value) for value in business_ids]

        if ids:
            for model in (
                ProductAvailability,
                SalesLineItem,
                InventorySnapshot,
                SalesCoverageDeclaration,
                Product,
                ImportBatch,
                BusinessMembership,
            ):
                db.execute(
                    delete(model).where(model.business_id.in_(ids))
                )

            db.execute(delete(Business).where(Business.id.in_(ids)))

        if user_ids:
            db.execute(
                delete(User).where(
                    User.id.in_([uuid.UUID(value) for value in user_ids])
                )
            )

        db.commit()


def business_dates(lookback_days=90):
    today = datetime.now(BUSINESS_ZONE).date()
    end = today - timedelta(days=1)
    start = end - timedelta(days=lookback_days - 1)
    return start, end


def declare_coverage(business_id, headers, start, end):
    return client.post(
        f"/api/v1/businesses/{business_id}/sales/coverage",
        headers=headers,
        json={
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "declaration_note": "Verified complete POS history for readiness test",
        },
    )


def seed_business_data(business_id, inventory_age_days=1):
    business_uuid = uuid.UUID(business_id)
    today = datetime.now(BUSINESS_ZONE).date()

    with SessionLocal() as db:
        batches = {}

        for dataset in ("products", "sales", "inventory"):
            batch = ImportBatch(
                business_id=business_uuid,
                dataset_type=dataset,
                original_filename=f"readiness-{dataset}.csv",
                storage_key=f"{uuid.uuid4().hex}.csv",
                file_size_bytes=1,
                file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
                status="imported",
                total_rows=2,
                valid_rows=2,
            )
            db.add(batch)
            db.flush()
            batches[dataset] = batch

        # Product 1 has planning inputs; product 2 deliberately does not.
        db.add_all([
            Product(
                business_id=business_uuid,
                import_batch_id=batches["products"].id,
                source_row_number=2,
                sku="PRED-001",
                product_name="Readiness Rice",
                category="Grocery",
                unit="kg",
                selling_price=Decimal("50.00"),
                cost_price=Decimal("35.00"),
                reorder_level=Decimal("10.000"),
                supplier_lead_time_days=7,
            ),
            Product(
                business_id=business_uuid,
                import_batch_id=batches["products"].id,
                source_row_number=3,
                sku="PRED-002",
                product_name="Readiness Sugar",
                category="Grocery",
                unit="kg",
                selling_price=Decimal("45.00"),
                cost_price=None,
                reorder_level=None,
                supplier_lead_time_days=None,
            ),
        ])

        db.flush()

        # Two real transaction dates, both inside the 90-day window.
        for index, days_ago in enumerate((10, 2), start=2):
            sale_day = today - timedelta(days=days_ago)
            db.add(
                SalesLineItem(
                    business_id=business_uuid,
                    import_batch_id=batches["sales"].id,
                    source_row_number=index,
                    transaction_id=f"PRED-TXN-{index}",
                    transaction_date=datetime.combine(
                        sale_day,
                        time(12, 0),
                        tzinfo=BUSINESS_ZONE,
                    ),
                    sku="PRED-001",
                    quantity=Decimal("2.000"),
                    unit_price=Decimal("50.00"),
                    discount_amount=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    net_amount=Decimal("100.00"),
                )
            )

        snapshot_day = today - timedelta(days=inventory_age_days)

        db.add(
            InventorySnapshot(
                business_id=business_uuid,
                import_batch_id=batches["inventory"].id,
                source_row_number=2,
                snapshot_date=snapshot_day,
                sku="PRED-001",
                quantity_on_hand=Decimal("30.000"),
                reorder_level=Decimal("10.000"),
                unit_cost=Decimal("35.00"),
            )
        )

        db.commit()



def seed_availability_evidence(business_id):
    """Seed complete and incomplete daily availability evidence."""
    business_uuid = uuid.UUID(business_id)
    today = datetime.now(BUSINESS_ZONE).date()

    with SessionLocal() as db:
        batch = ImportBatch(
            business_id=business_uuid,
            dataset_type="availability",
            original_filename="readiness-availability.csv",
            storage_key=f"{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=3,
            valid_rows=3,
        )
        db.add(batch)
        db.flush()

        db.add_all([
            ProductAvailability(
                business_id=business_uuid,
                import_batch_id=batch.id,
                source_row_number=2,
                availability_date=today - timedelta(days=3),
                sku="PRED-001",
                observed_minutes=600,
                available_minutes=0,
                observation_complete=True,
                source_note="Complete synthetic stockout observation.",
            ),
            ProductAvailability(
                business_id=business_uuid,
                import_batch_id=batch.id,
                source_row_number=3,
                availability_date=today - timedelta(days=2),
                sku="PRED-001",
                observed_minutes=120,
                available_minutes=0,
                observation_complete=False,
                source_note="Incomplete synthetic observation.",
            ),
        ])
        db.commit()



def readiness_request(business_id, headers, lookback_days=90):
    return client.get(
        f"/api/v1/businesses/{business_id}/predictive/readiness",
        headers=headers,
        params={"lookback_days": lookback_days},
    )


def test_complete_history_reports_observed_readiness(
    readiness_context,
):
    user_id, headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](headers)

    seed_business_data(business["id"])
    start, end = business_dates()

    declaration = declare_coverage(
        business["id"], headers, start, end
    )
    assert declaration.status_code == 201, declaration.text

    response = readiness_request(business["id"], headers)

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["sales_coverage"]["is_complete"] is True
    assert data["sales_transaction_count"] == 2
    assert data["sales_days_with_transactions"] == 2
    assert data["products_with_sales"] == 1
    assert Decimal(data["historical_revenue"]) == Decimal("200.00")
    assert Decimal(data["historical_units_sold"]) == Decimal("4.000")

    assert data["catalogue_product_count"] == 2
    assert data["products_with_inventory_snapshot"] == 1
    assert data["products_without_inventory_snapshot"] == 1
    assert data["stale_inventory_product_count"] == 0

    assert data["products_missing_supplier_lead_time"] == 1
    assert data["products_missing_reorder_level"] == 1

    assert data["revenue_forecast_ready"] is True
    assert data["observed_product_sales_forecast_ready"] is True

    # Missing availability evidence must remain unknown.
    availability = data["availability_summary"]
    assert availability["evidence_product_days"] == 0
    assert availability["unknown_product_days"] == 180
    assert availability["observed_availability_percent"] is None

    assert any(
        "availability evidence has not been recorded" in warning
        for warning in data["warnings"]
    )

    # Revenue forecasting must not be blocked by inventory or
    # stockout/reorder capabilities.
    assert data["blockers"] == []
    assert len(data["capability_limitations"]) == 2
    assert any(
        "no inventory snapshot" in warning
        for warning in data["warnings"]
    )

    # Inventory snapshots alone cannot establish daily availability.
    assert data["stockout_adjusted_demand_ready"] is False
    assert data["reorder_recommendations_ready"] is False


def test_missing_sales_coverage_blocks_revenue_readiness(
    readiness_context,
):
    user_id, headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](headers)

    seed_business_data(business["id"])

    response = readiness_request(business["id"], headers)

    assert response.status_code == 200
    data = response.json()

    assert data["sales_coverage"]["is_complete"] is False
    assert data["revenue_forecast_ready"] is False
    assert data["observed_product_sales_forecast_ready"] is False
    assert len(data["sales_coverage"]["missing_ranges"]) == 1


def test_stale_inventory_is_a_limitation_not_a_revenue_blocker(
    readiness_context,
):
    user_id, headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](headers)

    seed_business_data(
        business["id"],
        inventory_age_days=8,
    )

    start, end = business_dates()
    declaration = declare_coverage(
        business["id"], headers, start, end
    )
    assert declaration.status_code == 201

    response = readiness_request(business["id"], headers)

    assert response.status_code == 200
    data = response.json()

    assert data["stale_inventory_product_count"] == 1
    assert data["revenue_forecast_ready"] is True
    assert not any(
        "older than 7 days" in item
        for item in data["blockers"]
    )
    assert any(
        "older than 7 days" in item
        for item in data["warnings"]
    )


def test_short_history_cannot_enable_initial_forecast(
    readiness_context,
):
    user_id, headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](headers)

    seed_business_data(business["id"])

    start, end = business_dates(14)
    declaration = declare_coverage(
        business["id"], headers, start, end
    )
    assert declaration.status_code == 201

    response = readiness_request(
        business["id"], headers, lookback_days=14
    )

    assert response.status_code == 200
    data = response.json()

    assert data["sales_coverage"]["is_complete"] is True
    assert data["minimum_history_days"] == 28
    assert data["revenue_forecast_ready"] is False
    assert any(
        "At least 28 days" in item
        for item in data["blockers"]
    )


def test_outsider_cannot_read_predictive_readiness(
    readiness_context,
):
    owner_id, owner_headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](owner_headers)

    outsider_id, outsider_headers = readiness_context["create_user"]()

    response = readiness_request(
        business["id"], outsider_headers
    )

    assert response.status_code == 404


def test_invalid_lookback_days_are_rejected(
    readiness_context,
):
    user_id, headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](headers)

    response = readiness_request(
        business["id"], headers, lookback_days=400
    )

    assert response.status_code == 422


def test_availability_evidence_updates_readiness_without_enabling_demand_adjustment(
    readiness_context,
):
    _, headers = readiness_context["create_user"]()
    business = readiness_context["create_business"](headers)

    seed_business_data(business["id"])

    start, end = business_dates()
    declaration = declare_coverage(
        business["id"], headers, start, end
    )
    assert declaration.status_code == 201

    seed_availability_evidence(business["id"])

    response = readiness_request(business["id"], headers)

    assert response.status_code == 200, response.text
    data = response.json()
    availability = data["availability_summary"]

    assert availability["requested_start_date"] == start.isoformat()
    assert availability["requested_end_date"] == end.isoformat()
    assert availability["catalogue_product_count"] == 2
    assert availability["product_day_slots"] == 180

    assert availability["evidence_product_days"] == 2
    assert availability["complete_observation_product_days"] == 1
    assert availability["partial_observation_product_days"] == 1
    assert availability["unknown_product_days"] == 178

    assert availability["full_stockout_product_days"] == 1
    assert availability["partial_stockout_product_days"] == 0

    assert availability["observed_minutes"] == 720
    assert availability["available_minutes"] == 0
    assert Decimal(
        availability["observed_availability_percent"]
    ) == Decimal("0.00")

    assert any(
        "availability evidence covers" in warning
        for warning in data["warnings"]
    )

    # Evidence does not automatically establish unconstrained demand.
    assert data["stockout_adjusted_demand_ready"] is False
    assert data["reorder_recommendations_ready"] is False

    assert any(
        "demand-correction methodology" in limitation
        for limitation in data["capability_limitations"]
    )
    assert not any(
        "demand-correction methodology" in blocker
        for blocker in data["blockers"]
    )
