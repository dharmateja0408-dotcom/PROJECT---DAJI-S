from conftest import register_verified
import uuid
from datetime import date
from decimal import Decimal
from hashlib import sha256

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    InventorySnapshot,
    Product,
    User,
)
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)


def create_user():
    email = f"inventory-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Inventory Analytics Test User",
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
            "name": f"Inventory Test Store {uuid.uuid4().hex[:8]}",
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


def make_batch(business_id, dataset_type, filename):
    return ImportBatch(
        business_id=business_id,
        dataset_type=dataset_type,
        original_filename=filename,
        storage_key=f"{uuid.uuid4().hex}.csv",
        file_size_bytes=1,
        file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
        status="imported",
        total_rows=5,
        valid_rows=5,
    )


def seed_inventory(business_id):
    business_uuid = uuid.UUID(business_id)

    with SessionLocal() as db:
        product_batch = make_batch(
            business_uuid,
            "products",
            "inventory-test-products.csv",
        )
        inventory_batch = make_batch(
            business_uuid,
            "inventory",
            "inventory-test-snapshots.csv",
        )

        db.add_all([product_batch, inventory_batch])
        db.flush()

        product_rows = [
            ("SKU-A", "Test Rice", "Grocery", "75.00", "60.00", "20"),
            ("SKU-B", "Test Sugar", "Grocery", "48.00", "39.00", "15"),
            ("SKU-C", "Test Oil", "Grocery", "145.00", "125.00", "10"),
            ("SKU-D", "No Snapshot Product", "Grocery", "50.00", None, "5"),
            ("SKU-E", "Unvalued Product", "Grocery", "30.00", None, None),
        ]

        for index, (sku, name, category, selling, cost, reorder) in enumerate(
            product_rows,
            start=2,
        ):
            db.add(
                Product(
                    business_id=business_uuid,
                    import_batch_id=product_batch.id,
                    source_row_number=index,
                    sku=sku,
                    product_name=name,
                    category=category,
                    unit="each",
                    selling_price=Decimal(selling),
                    cost_price=Decimal(cost) if cost is not None else None,
                    reorder_level=(
                        Decimal(reorder) if reorder is not None else None
                    ),
                )
            )

        db.flush()

        # SKU-A has an older snapshot with 100 units.
        # Its newest snapshot has only 10 units.
        snapshot_rows = [
            (2, date(2026, 12, 16), "SKU-A", "100", "20", "50"),
            (3, date(2026, 12, 18), "SKU-A", "10", None, None),
            (4, date(2026, 12, 18), "SKU-B", "0", None, "39"),
            (5, date(2026, 12, 17), "SKU-C", "25", "10", "125"),
            (6, date(2026, 12, 18), "SKU-E", "2", None, None),
        ]

        for row_number, snapshot_date, sku, qty, reorder, cost in snapshot_rows:
            db.add(
                InventorySnapshot(
                    business_id=business_uuid,
                    import_batch_id=inventory_batch.id,
                    source_row_number=row_number,
                    snapshot_date=snapshot_date,
                    sku=sku,
                    quantity_on_hand=Decimal(qty),
                    reorder_level=(
                        Decimal(reorder) if reorder is not None else None
                    ),
                    unit_cost=(
                        Decimal(cost) if cost is not None else None
                    ),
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
                delete(InventorySnapshot).where(
                    InventorySnapshot.business_id.in_(business_uuids)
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


def test_owner_gets_latest_inventory_summary():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_inventory(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/inventory/summary",
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert data["latest_snapshot_date"] == "2026-12-18"
        assert data["oldest_snapshot_date"] == "2026-12-16"
        assert data["product_count"] == 4
        assert data["products_without_snapshot"] == 1
        assert data["inventory_safety"]["status"] == "unverified"
        for field in ("total_units", "low_stock_count", "out_of_stock_count",
                      "reorder_level_unset_count", "total_inventory_value", "unvalued_product_count"):
            assert data[field] is None
        assert data["products"] == []
        history = [r for r in data["observations"] if r["sku"] == "SKU-A"]
        assert [(r["snapshot_date"], Decimal(r["quantity_on_hand"])) for r in history] == [
            ("2026-12-18", Decimal("10")), ("2026-12-16", Decimal("100")),
        ]
        assert any(r["sku"] == "SKU-B" and Decimal(r["quantity_on_hand"]) == 0 for r in data["observations"])
        assert not any(r["sku"] == "SKU-D" for r in data["observations"])

    finally:
        cleanup([user_id], business_ids)


def test_product_limit_marks_truncated_results():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_inventory(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/inventory/summary",
            params={"product_limit": 2},
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert data["product_count"] == 4
        # A limit must not turn observations into a ranked current-stock list.
        assert data["products"] == []
        assert data["products_truncated"] is False
        assert data["inventory_safety"]["status"] == "unverified"
        assert len(data["observations"]) == 5

    finally:
        cleanup([user_id], business_ids)


def test_viewer_can_read_inventory_summary():
    owner_id, owner_headers = create_user()
    viewer_id, viewer_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        add_member(business_id, viewer_id, "viewer")
        seed_inventory(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/inventory/summary",
            headers=viewer_headers,
        )

        assert response.status_code == 200
        assert response.json()["product_count"] == 4

    finally:
        cleanup([owner_id, viewer_id], business_ids)


def test_non_member_cannot_read_another_business_inventory():
    owner_id, owner_headers = create_user()
    outsider_id, outsider_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/inventory/summary",
            headers=outsider_headers,
        )

        assert response.status_code == 404

    finally:
        cleanup([owner_id, outsider_id], business_ids)


def test_empty_business_returns_unknown_inventory_metrics():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/inventory/summary",
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert data["product_count"] == 0
        assert data["products_without_snapshot"] == 0
        for field in ("total_units", "low_stock_count", "out_of_stock_count",
                      "total_inventory_value", "unvalued_product_count"):
            assert data[field] is None
        assert data["products"] == []
        assert data["observations"] == []
        assert data["inventory_safety"]["status"] == "unverified"

    finally:
        cleanup([user_id], business_ids)
