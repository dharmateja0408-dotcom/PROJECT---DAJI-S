from conftest import register_verified
import uuid
from datetime import date
from decimal import Decimal
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    Product,
    ProductAvailability,
    User,
)
from app.db.session import SessionLocal
from app.main import app
from app.schemas.product_availability import ProductAvailabilitySummaryRead
from app.services.product_availability_analytics import (
    get_product_availability_summary,
)


client = TestClient(app)

START_DATE = date(2026, 12, 10)
END_DATE = date(2026, 12, 12)


@pytest.fixture
def availability_context():
    user_ids = []
    business_ids = []

    def create_user():
        email = f"availability-analytics-{uuid.uuid4().hex}@example.com"
        password = "SecurePassword123!"

        registration = register_verified(client,
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Availability Analytics Test User",
                "password": password,
            },
        )
        assert registration.status_code == 201, registration.text

        user_id = registration.json()["id"]
        user_ids.append(user_id)

        login = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text

        return user_id, {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }

    def create_business(headers):
        response = client.post(
            "/api/v1/businesses/",
            headers=headers,
            json={
                "name": f"Availability Analytics {uuid.uuid4().hex[:8]}",
                "business_type": "supermarket",
                "timezone": "Asia/Kolkata",
            },
        )
        assert response.status_code == 201, response.text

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


def seed_availability_data(business_id):
    business_uuid = uuid.UUID(business_id)

    entries = [
        # Product A: complete observation with partial stockout.
        ("A-001", date(2026, 12, 10), 600, 420, True),
        # Product A: complete observation, available throughout.
        ("A-001", date(2026, 12, 11), 480, 480, True),
        # Product A: confirmed full stockout.
        ("A-001", date(2026, 12, 12), 300, 0, True),
        # Product B: zero availability, but only partial observation.
        ("B-001", date(2026, 12, 10), 120, 0, False),
        # Product B: partial availability, but only partial observation.
        ("B-001", date(2026, 12, 12), 60, 30, False),
        # Product C deliberately has no availability records.
    ]

    with SessionLocal() as db:
        product_batch = ImportBatch(
            business_id=business_uuid,
            dataset_type="products",
            original_filename="analytics-products.csv",
            storage_key=f"{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=4,
            valid_rows=4,
        )
        availability_batch = ImportBatch(
            business_id=business_uuid,
            dataset_type="availability",
            original_filename="analytics-availability.csv",
            storage_key=f"{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=len(entries) + 1,
            valid_rows=len(entries) + 1,
        )

        db.add_all([product_batch, availability_batch])
        db.flush()

        db.add_all([
            Product(
                business_id=business_uuid,
                import_batch_id=product_batch.id,
                source_row_number=2,
                sku="A-001",
                product_name="Analytics Rice",
                category="Grocery",
                unit="kg",
                selling_price=Decimal("50.00"),
            ),
            Product(
                business_id=business_uuid,
                import_batch_id=product_batch.id,
                source_row_number=3,
                sku="B-001",
                product_name="Analytics Milk",
                category="Dairy",
                unit="each",
                selling_price=Decimal("30.00"),
            ),
            Product(
                business_id=business_uuid,
                import_batch_id=product_batch.id,
                source_row_number=4,
                sku="C-001",
                product_name="Analytics Soap",
                category="Personal Care",
                unit="each",
                selling_price=Decimal("25.00"),
            ),
        ])
        db.flush()

        db.add_all([
            ProductAvailability(
                business_id=business_uuid,
                import_batch_id=availability_batch.id,
                source_row_number=index + 2,
                sku=sku,
                availability_date=availability_date,
                observed_minutes=observed,
                available_minutes=available,
                observation_complete=complete,
            )
            for index, (
                sku,
                availability_date,
                observed,
                available,
                complete,
            ) in enumerate(entries)
        ])

        db.commit()


def test_availability_summary_classifies_evidence_correctly(
    availability_context,
):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)
    seed_availability_data(business["id"])

    with SessionLocal() as db:
        summary = get_product_availability_summary(
            db,
            business_id=uuid.UUID(business["id"]),
            start_date=START_DATE,
            end_date=END_DATE,
            product_limit=10,
        )

    # Validate that the complete summary conforms to its API schema.
    ProductAvailabilitySummaryRead.model_validate(summary)

    assert summary["calendar_days"] == 3
    assert summary["catalogue_product_count"] == 3
    assert summary["product_day_slots"] == 9

    assert summary["products_with_evidence"] == 2
    assert summary["products_without_evidence"] == 1

    assert summary["evidence_product_days"] == 5
    assert summary["complete_observation_product_days"] == 3
    assert summary["partial_observation_product_days"] == 2
    assert summary["unknown_product_days"] == 4

    assert summary["full_stockout_product_days"] == 1
    assert summary["partial_stockout_product_days"] == 1
    assert summary["complete_no_stockout_product_days"] == 1

    assert summary["observed_minutes"] == 1560
    assert summary["available_minutes"] == 930
    assert summary["observed_unavailable_minutes"] == 630
    assert summary["complete_observation_unavailable_minutes"] == 480

    assert summary["evidence_coverage_percent"] == Decimal("55.56")
    assert summary["complete_observation_coverage_percent"] == Decimal("33.33")
    assert summary["observed_availability_percent"] == Decimal("59.62")

    products = {product["sku"]: product for product in summary["products"]}

    product_a = products["A-001"]
    assert product_a["evidence_days"] == 3
    assert product_a["complete_observation_days"] == 3
    assert product_a["full_stockout_days"] == 1
    assert product_a["partial_stockout_days"] == 1
    assert product_a["complete_no_stockout_days"] == 1
    assert product_a["observed_availability_percent"] == Decimal("65.22")

    product_b = products["B-001"]
    assert product_b["evidence_days"] == 2
    assert product_b["partial_observation_days"] == 2
    assert product_b["unknown_calendar_days"] == 1

    # Zero available minutes in a partial observation must NOT be
    # reported as a confirmed full-day stockout.
    assert product_b["full_stockout_days"] == 0
    assert product_b["partial_stockout_days"] == 0

    product_c = products["C-001"]
    assert product_c["evidence_days"] == 0
    assert product_c["unknown_calendar_days"] == 3
    assert product_c["observed_minutes"] == 0
    assert product_c["observed_availability_percent"] is None


def test_product_limit_does_not_change_catalogue_wide_totals(
    availability_context,
):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)
    seed_availability_data(business["id"])

    with SessionLocal() as db:
        summary = get_product_availability_summary(
            db,
            business_id=uuid.UUID(business["id"]),
            start_date=START_DATE,
            end_date=END_DATE,
            product_limit=2,
        )

    assert summary["catalogue_product_count"] == 3
    assert summary["products_returned"] == 2
    assert summary["products_truncated"] == 1
    assert [item["sku"] for item in summary["products"]] == [
        "A-001",
        "B-001",
    ]

    # Totals must still include the third product with no evidence.
    assert summary["product_day_slots"] == 9
    assert summary["unknown_product_days"] == 4
    assert summary["products_without_evidence"] == 1


def test_empty_catalogue_returns_zero_metrics(availability_context):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)

    with SessionLocal() as db:
        summary = get_product_availability_summary(
            db,
            business_id=uuid.UUID(business["id"]),
            start_date=START_DATE,
            end_date=END_DATE,
        )

    ProductAvailabilitySummaryRead.model_validate(summary)

    assert summary["catalogue_product_count"] == 0
    assert summary["product_day_slots"] == 0
    assert summary["unknown_product_days"] == 0
    assert summary["products"] == []
    assert summary["evidence_coverage_percent"] == Decimal("0.00")
    assert summary["complete_observation_coverage_percent"] == Decimal("0.00")
    assert summary["observed_availability_percent"] is None


def test_invalid_date_range_is_rejected(availability_context):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)

    with SessionLocal() as db:
        with pytest.raises(ValueError, match="start_date"):
            get_product_availability_summary(
                db,
                business_id=uuid.UUID(business["id"]),
                start_date=END_DATE,
                end_date=START_DATE,
            )


def test_invalid_product_limit_is_rejected(availability_context):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)

    with SessionLocal() as db:
        with pytest.raises(ValueError, match="product_limit"):
            get_product_availability_summary(
                db,
                business_id=uuid.UUID(business["id"]),
                start_date=START_DATE,
                end_date=END_DATE,
                product_limit=0,
            )


def test_availability_summary_api_returns_analytics(availability_context):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)
    seed_availability_data(business["id"])

    response = client.get(
        f"/api/v1/businesses/{business['id']}/availability/summary",
        headers=headers,
        params={
            "start_date": START_DATE.isoformat(),
            "end_date": END_DATE.isoformat(),
            "product_limit": 10,
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["business_id"] == business["id"]
    assert data["catalogue_product_count"] == 3
    assert data["full_stockout_product_days"] == 1
    assert data["partial_observation_product_days"] == 2
    assert data["unknown_product_days"] == 4
    assert len(data["products"]) == 3


def test_availability_summary_api_rejects_invalid_date_range(
    availability_context,
):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)

    response = client.get(
        f"/api/v1/businesses/{business['id']}/availability/summary",
        headers=headers,
        params={
            "start_date": END_DATE.isoformat(),
            "end_date": START_DATE.isoformat(),
        },
    )

    assert response.status_code == 422
    assert "start_date" in response.json()["detail"]


def test_availability_summary_api_rejects_future_dates(
    availability_context,
):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)

    future_date = (
        datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
    )

    response = client.get(
        f"/api/v1/businesses/{business['id']}/availability/summary",
        headers=headers,
        params={
            "start_date": future_date.isoformat(),
            "end_date": future_date.isoformat(),
        },
    )

    assert response.status_code == 422
    assert "future business dates" in response.json()["detail"]


def test_availability_summary_api_blocks_non_members(availability_context):
    _, owner_headers = availability_context["create_user"]()
    business = availability_context["create_business"](owner_headers)
    _, outsider_headers = availability_context["create_user"]()

    response = client.get(
        f"/api/v1/businesses/{business['id']}/availability/summary",
        headers=outsider_headers,
        params={
            "start_date": START_DATE.isoformat(),
            "end_date": END_DATE.isoformat(),
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Business not found."


def test_availability_summary_api_enforces_product_limit(availability_context):
    _, headers = availability_context["create_user"]()
    business = availability_context["create_business"](headers)

    response = client.get(
        f"/api/v1/businesses/{business['id']}/availability/summary",
        headers=headers,
        params={
            "start_date": START_DATE.isoformat(),
            "end_date": END_DATE.isoformat(),
            "product_limit": 201,
        },
    )

    assert response.status_code == 422, response.text
