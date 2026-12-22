from conftest import register_verified
import uuid
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    Product,
    SalesLineItem,
    User,
)
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)
BUSINESS_ZONE = ZoneInfo("Asia/Kolkata")


def create_user():
    email = f"sales-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Sales Analytics Test User",
            "password": password,
        },
    )
    assert registration.status_code == 201

    user_id = registration.json()["id"]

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
            "name": f"Sales Test Store {uuid.uuid4().hex[:8]}",
            "business_type": "supermarket",
            "timezone": "Asia/Kolkata",
        },
    )
    assert response.status_code == 201
    return response.json()


def add_member(business_id, user_id, role):
    with SessionLocal() as db:
        db.add(
            BusinessMembership(
                business_id=uuid.UUID(business_id),
                user_id=uuid.UUID(user_id),
                role=role,
                is_active=True,
            )
        )
        db.commit()


def seed_sales(business_id):
    business_uuid = uuid.UUID(business_id)

    with SessionLocal() as db:
        products_batch = ImportBatch(
            business_id=business_uuid,
            dataset_type="products",
            original_filename="test-products.csv",
            storage_key=f"{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=3,
            valid_rows=3,
        )
        sales_batch = ImportBatch(
            business_id=business_uuid,
            dataset_type="sales",
            original_filename="test-sales.csv",
            storage_key=f"{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=4,
            valid_rows=4,
        )

        db.add_all([products_batch, sales_batch])
        db.flush()

        product_rows = [
            ("SKU-RICE", "Test Rice", "Grocery", "75.00", "60.00"),
            ("SKU-SUGAR", "Test Sugar", "Grocery", "48.00", "39.00"),
            ("SKU-OIL", "Test Oil", "Grocery", "145.00", "125.00"),
        ]

        for index, (sku, name, category, selling, cost) in enumerate(
            product_rows,
            start=2,
        ):
            db.add(
                Product(
                    business_id=business_uuid,
                    import_batch_id=products_batch.id,
                    source_row_number=index,
                    sku=sku,
                    product_name=name,
                    category=category,
                    unit="each",
                    selling_price=Decimal(selling),
                    cost_price=Decimal(cost),
                )
            )

        db.flush()

        sales_rows = [
            ("TXN-001", "SKU-RICE", 2, "75.00", "150.00", 17, 10, 0),
            ("TXN-001", "SKU-SUGAR", 1, "48.00", "48.00", 17, 10, 30),
            ("TXN-002", "SKU-RICE", 1, "75.00", "75.00", 17, 15, 0),
            ("TXN-003", "SKU-OIL", 1, "145.00", "145.00", 18, 10, 0),
        ]

        for row_number, row in enumerate(sales_rows, start=2):
            (
                transaction_id,
                sku,
                quantity,
                unit_price,
                net_amount,
                day,
                hour,
                minute,
            ) = row

            db.add(
                SalesLineItem(
                    business_id=business_uuid,
                    import_batch_id=sales_batch.id,
                    source_row_number=row_number,
                    transaction_id=transaction_id,
                    transaction_date=datetime(
                        2026,
                        12,
                        day,
                        hour,
                        minute,
                        tzinfo=BUSINESS_ZONE,
                    ),
                    sku=sku,
                    quantity=Decimal(str(quantity)),
                    unit_price=Decimal(unit_price),
                    discount_amount=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    net_amount=Decimal(net_amount),
                )
            )

        db.commit()


def cleanup(user_ids, business_ids):
    business_uuids = [
        uuid.UUID(value) for value in business_ids
    ]

    with SessionLocal() as db:
        if business_uuids:
            db.execute(
                delete(SalesLineItem).where(
                    SalesLineItem.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(Product).where(
                    Product.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(ImportBatch).where(
                    ImportBatch.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(Business).where(
                    Business.id.in_(business_uuids)
                )
            )

        if user_ids:
            db.execute(
                delete(User).where(
                    User.id.in_(
                        [uuid.UUID(value) for value in user_ids]
                    )
                )
            )

        db.commit()


def test_owner_gets_real_sales_summary():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_sales(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/sales/summary",
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert data["timezone"] == "Asia/Kolkata"
        assert Decimal(data["total_revenue"]) == Decimal("418.00")
        assert data["transaction_count"] == 3
        assert Decimal(data["average_order_value"]) == Decimal("139.33")
        assert Decimal(data["units_sold"]) == Decimal("5")

        assert [
            item["sale_date"] for item in data["daily_sales"]
        ] == ["2026-12-17", "2026-12-18"]

        assert [
            Decimal(item["revenue"]) for item in data["daily_sales"]
        ] == [Decimal("273.00"), Decimal("145.00")]

        assert data["top_products"][0]["sku"] == "SKU-RICE"
        assert Decimal(data["top_products"][0]["revenue"]) == Decimal("225.00")
        assert data["recent_transactions"][0]["transaction_id"] == "TXN-003"

    finally:
        cleanup([user_id], business_ids)


def test_date_filters_use_business_local_calendar_days():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_sales(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/sales/summary",
            params={
                "start_date": "2026-12-18",
                "end_date": "2026-12-18",
            },
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert Decimal(data["total_revenue"]) == Decimal("145.00")
        assert data["transaction_count"] == 1
        assert data["daily_sales"][0]["sale_date"] == "2026-12-18"

    finally:
        cleanup([user_id], business_ids)


def test_viewer_can_read_sales_summary():
    owner_id, owner_headers = create_user()
    viewer_id, viewer_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        add_member(business_id, viewer_id, "viewer")
        seed_sales(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/sales/summary",
            headers=viewer_headers,
        )

        assert response.status_code == 200
        assert response.json()["transaction_count"] == 3

    finally:
        cleanup([owner_id, viewer_id], business_ids)


def test_non_member_cannot_read_another_business_sales():
    owner_id, owner_headers = create_user()
    outsider_id, outsider_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/sales/summary",
            headers=outsider_headers,
        )

        assert response.status_code == 404

    finally:
        cleanup([owner_id, outsider_id], business_ids)


def test_empty_business_returns_zero_metrics():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/sales/summary",
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert Decimal(data["total_revenue"]) == Decimal("0.00")
        assert data["transaction_count"] == 0
        assert Decimal(data["average_order_value"]) == Decimal("0.00")
        assert Decimal(data["units_sold"]) == Decimal("0")
        assert data["daily_sales"] == []
        assert data["top_products"] == []
        assert data["recent_transactions"] == []

    finally:
        cleanup([user_id], business_ids)


def test_start_date_after_end_date_is_rejected():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/sales/summary",
            params={
                "start_date": "2026-12-19",
                "end_date": "2026-12-18",
            },
            headers=headers,
        )

        assert response.status_code == 422

    finally:
        cleanup([user_id], business_ids)
