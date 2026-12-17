import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.db.models import (
    Business,
    BusinessMembership,
    CustomerFeedback,
    ImportBatch,
    ImportIssue,
    InventorySnapshot,
    Product,
    SalesLineItem,
    User,
)
from app.db.session import SessionLocal
from app.main import app
from app.services.ingestion.file_storage import get_stored_file_path

client = TestClient(app)


def create_user():
    email = f"confirm-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Import Confirmation User",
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
            "name": f"Confirmation Store {uuid.uuid4().hex[:8]}",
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


def upload_csv(
    business_id,
    headers,
    dataset_type,
    filename,
    content,
):
    return client.post(
        f"/api/v1/businesses/{business_id}/imports",
        headers=headers,
        data={"dataset_type": dataset_type},
        files={
            "file": (filename, content, "text/csv"),
        },
    )


def confirm_import(business_id, batch_id, headers):
    return client.post(
        f"/api/v1/businesses/{business_id}/imports/{batch_id}/confirm",
        headers=headers,
    )


def cleanup(user_ids, business_ids):
    business_uuids = [
        uuid.UUID(value) for value in business_ids
    ]

    with SessionLocal() as db:
        if business_uuids:
            batch_ids = select(ImportBatch.id).where(
                ImportBatch.business_id.in_(business_uuids)
            )

            # Delete dependent retail rows before their referenced products.
            db.execute(
                delete(SalesLineItem).where(
                    SalesLineItem.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(InventorySnapshot).where(
                    InventorySnapshot.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(CustomerFeedback).where(
                    CustomerFeedback.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(Product).where(
                    Product.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(ImportIssue).where(
                    ImportIssue.batch_id.in_(batch_ids)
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
            user_uuids = [uuid.UUID(value) for value in user_ids]
            db.execute(
                delete(User).where(User.id.in_(user_uuids))
            )

        db.commit()


def assert_count(model, business_id, expected):
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count())
            .select_from(model)
            .where(model.business_id == uuid.UUID(business_id))
        )
        assert count == expected


def create_and_confirm_products(business_id, headers, content):
    uploaded = upload_csv(
        business_id,
        headers,
        "products",
        "products.csv",
        content,
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["status"] == "validated"

    confirmed = confirm_import(
        business_id,
        uploaded.json()["id"],
        headers,
    )
    assert confirmed.status_code == 200
    return uploaded.json()["id"]


def test_confirmation_imports_all_four_dataset_types(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        # First import the product catalogue. Other datasets reference its SKU.
        product_batch_id = create_and_confirm_products(
            business_id,
            headers,
            (
                b"sku,product_name,selling_price,category,cost_price,reorder_level\n"
                b"P100,Milk,50.00,Dairy,40.00,10.000\n"
            ),
        )

        assert_count(Product, business_id, 1)

        # Import sales.
        sales = upload_csv(
            business_id,
            headers,
            "sales",
            "sales.csv",
            (
                b"transaction_id,transaction_date,sku,quantity,"
                b"unit_price,net_amount\n"
                b"T100,2026-12-18T10:30:00+05:30,P100,2.000,50.00,100.00\n"
            ),
        )
        assert sales.status_code == 201
        assert sales.json()["status"] == "validated"

        sales_confirmation = confirm_import(
            business_id,
            sales.json()["id"],
            headers,
        )
        assert sales_confirmation.status_code == 200
        assert sales_confirmation.json()["status"] == "imported"
        assert sales_confirmation.json()["imported_rows"] == 1
        assert_count(SalesLineItem, business_id, 1)

        # Import inventory.
        inventory = upload_csv(
            business_id,
            headers,
            "inventory",
            "inventory.csv",
            (
                b"snapshot_date,sku,quantity_on_hand,reorder_level,unit_cost\n"
                b"2026-12-18,P100,100.000,10.000,40.00\n"
            ),
        )
        assert inventory.status_code == 201
        assert inventory.json()["status"] == "validated"

        inventory_confirmation = confirm_import(
            business_id,
            inventory.json()["id"],
            headers,
        )
        assert inventory_confirmation.status_code == 200
        assert inventory_confirmation.json()["imported_rows"] == 1
        assert_count(InventorySnapshot, business_id, 1)

        # Import customer feedback.
        feedback = upload_csv(
            business_id,
            headers,
            "feedback",
            "feedback.csv",
            (
                b"feedback_id,submitted_at,rating,review_text,channel\n"
                b"F100,2026-12-18T11:00:00+05:30,5,Excellent service,online\n"
            ),
        )
        assert feedback.status_code == 201
        assert feedback.json()["status"] == "validated"

        feedback_confirmation = confirm_import(
            business_id,
            feedback.json()["id"],
            headers,
        )
        assert feedback_confirmation.status_code == 200
        assert feedback_confirmation.json()["imported_rows"] == 1
        assert_count(CustomerFeedback, business_id, 1)

        # Check final states and verify originals were removed.
        with SessionLocal() as db:
            batch_ids = [
                product_batch_id,
                sales.json()["id"],
                inventory.json()["id"],
                feedback.json()["id"],
            ]

            batches = db.execute(
                select(ImportBatch).where(
                    ImportBatch.id.in_(
                        [uuid.UUID(item) for item in batch_ids]
                    )
                )
            ).scalars().all()

            assert len(batches) == 4
            assert all(batch.status == "imported" for batch in batches)

            storage_keys = {
                str(batch.id): batch.storage_key
                for batch in batches
            }

        for batch_id, storage_key in storage_keys.items():
            stored_path = get_stored_file_path(
                uuid.UUID(business_id),
                storage_key,
                tmp_path,
            )
            assert not stored_path.exists()

    finally:
        cleanup([owner_id], business_ids)


def test_repeated_confirmation_does_not_duplicate_records(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        batch_id = create_and_confirm_products(
            business_id,
            headers,
            b"sku,product_name,selling_price\nP200,Rice,80.00\n",
        )

        repeated = confirm_import(business_id, batch_id, headers)

        assert repeated.status_code == 409
        assert_count(Product, business_id, 1)

    finally:
        cleanup([owner_id], business_ids)


def test_missing_product_sku_fails_sales_import_without_partial_rows(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        uploaded = upload_csv(
            business_id,
            headers,
            "sales",
            "sales-missing-product.csv",
            (
                b"transaction_id,transaction_date,sku,quantity,"
                b"unit_price,net_amount\n"
                b"T200,2026-12-18T10:00:00+05:30,MISSING,1.000,50.00,50.00\n"
            ),
        )
        assert uploaded.status_code == 201
        assert uploaded.json()["status"] == "validated"

        response = confirm_import(
            business_id,
            uploaded.json()["id"],
            headers,
        )

        assert response.status_code == 409
        assert_count(SalesLineItem, business_id, 0)

        with SessionLocal() as db:
            batch = db.get(
                ImportBatch,
                uuid.UUID(uploaded.json()["id"]),
            )
            assert batch.status == "failed"

            issues = db.execute(
                select(ImportIssue).where(
                    ImportIssue.batch_id == batch.id
                )
            ).scalars().all()

            assert any(
                issue.issue_code == "unknown_product_sku"
                for issue in issues
            )

    finally:
        cleanup([owner_id], business_ids)


def test_viewer_cannot_confirm_import(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    viewer_id, viewer_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)
        add_member(business_id, viewer_id, "viewer")

        uploaded = upload_csv(
            business_id,
            owner_headers,
            "products",
            "products.csv",
            b"sku,product_name,selling_price\nP300,Tea,20.00\n",
        )
        assert uploaded.status_code == 201

        response = confirm_import(
            business_id,
            uploaded.json()["id"],
            viewer_headers,
        )

        assert response.status_code == 403
        assert_count(Product, business_id, 0)

    finally:
        cleanup(
            [owner_id, viewer_id],
            business_ids,
        )


def test_tampered_file_is_rejected_and_batch_marked_failed(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        uploaded = upload_csv(
            business_id,
            headers,
            "products",
            "products.csv",
            b"sku,product_name,selling_price\nP400,Tea,20.00\n",
        )
        assert uploaded.status_code == 201

        with SessionLocal() as db:
            batch = db.get(
                ImportBatch,
                uuid.UUID(uploaded.json()["id"]),
            )
            stored_path = get_stored_file_path(
                uuid.UUID(business_id),
                batch.storage_key,
                tmp_path,
            )

        # Same byte length; the hash must still detect the change.
        original_size = stored_path.stat().st_size
        stored_path.write_bytes(
            b"sku,product_name,selling_price\nP400,Tea,30.00\n"
        )
        assert stored_path.stat().st_size == original_size

        response = confirm_import(
            business_id,
            uploaded.json()["id"],
            headers,
        )

        assert response.status_code == 409
        assert_count(Product, business_id, 0)

        with SessionLocal() as db:
            batch = db.get(
                ImportBatch,
                uuid.UUID(uploaded.json()["id"]),
            )
            assert batch.status == "failed"

    finally:
        cleanup([owner_id], business_ids)


def test_confirmation_rolls_back_staged_rows_on_unexpected_failure(
    tmp_path,
    monkeypatch,
):
    import app.api.routes.imports as imports_route

    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        uploaded = upload_csv(
            business_id,
            headers,
            "products",
            "products.csv",
            b"sku,product_name,selling_price\nP500,Milk,50.00\n",
        )
        assert uploaded.status_code == 201

        def fail_after_staging(db, batch, file_path, business_timezone):
            db.add(
                Product(
                    business_id=batch.business_id,
                    import_batch_id=batch.id,
                    source_row_number=2,
                    sku="P500",
                    product_name="Milk",
                    unit="each",
                    selling_price="50.00",
                )
            )
            db.flush()
            raise RuntimeError("Simulated failure after database flush.")

        monkeypatch.setattr(
            imports_route,
            "import_validated_batch",
            fail_after_staging,
        )

        response = confirm_import(
            business_id,
            uploaded.json()["id"],
            headers,
        )

        assert response.status_code == 500
        assert_count(Product, business_id, 0)

        with SessionLocal() as db:
            batch = db.get(
                ImportBatch,
                uuid.UUID(uploaded.json()["id"]),
            )
            assert batch.status == "validated"

    finally:
        cleanup([owner_id], business_ids)
