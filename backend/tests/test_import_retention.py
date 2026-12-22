from conftest import register_verified
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from app.core.config import settings
from app.db.models import (
    Business,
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
from app.services.ingestion.retention import cleanup_expired_import_files

client = TestClient(app)


def create_user():
    email = f"retention-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Retention Test User",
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
            "name": f"Retention Store {uuid.uuid4().hex[:8]}",
            "business_type": "supermarket",
            "timezone": "Asia/Kolkata",
        },
    )
    assert response.status_code == 201
    return response.json()


def upload_products(business_id, headers):
    response = client.post(
        f"/api/v1/businesses/{business_id}/imports",
        headers=headers,
        data={"dataset_type": "products"},
        files={
            "file": (
                "products.csv",
                b"sku,product_name,selling_price\nR001,Milk,50.00\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 201
    return response.json()


def cleanup(user_ids, business_ids):
    business_uuids = [uuid.UUID(item) for item in business_ids]

    with SessionLocal() as db:
        if business_uuids:
            batch_ids = select(ImportBatch.id).where(
                ImportBatch.business_id.in_(business_uuids)
            )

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
            db.execute(
                delete(User).where(
                    User.id.in_([uuid.UUID(item) for item in user_ids])
                )
            )

        db.commit()


def get_batch_and_path(batch_id, business_id, storage_root):
    with SessionLocal() as db:
        batch = db.get(ImportBatch, uuid.UUID(batch_id))
        assert batch is not None

        storage_key = batch.storage_key
        path = get_stored_file_path(
            uuid.UUID(business_id),
            storage_key,
            storage_root,
        )

        return path, batch.status, batch.source_file_deleted_at


def age_batch(batch_id, days=31):
    old_created_at = datetime.now(timezone.utc) - timedelta(days=days)

    with SessionLocal() as db:
        db.execute(
            update(ImportBatch)
            .where(ImportBatch.id == uuid.UUID(batch_id))
            .values(created_at=old_created_at)
        )
        db.commit()


def test_dry_run_does_not_delete_or_modify_files(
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

        uploaded = upload_products(business_id, headers)
        batch_id = uploaded["id"]
        age_batch(batch_id)

        path, initial_status, initial_deleted_at = get_batch_and_path(
            batch_id,
            business_id,
            tmp_path,
        )
        assert path.is_file()
        assert initial_status == "validated"
        assert initial_deleted_at is None

        with SessionLocal() as db:
            result = cleanup_expired_import_files(
                db,
                storage_root=tmp_path,
                retention_days=30,
                dry_run=True,
            )

        assert result.dry_run is True
        assert result.candidates == 1
        assert result.expired_batches == 1
        assert result.files_deleted == 0
        assert path.is_file()

        path_after, status_after, deleted_at_after = get_batch_and_path(
            batch_id,
            business_id,
            tmp_path,
        )
        assert path_after.is_file()
        assert status_after == "validated"
        assert deleted_at_after is None

    finally:
        cleanup([owner_id], business_ids)


def test_expired_validated_batch_file_is_deleted_and_history_retained(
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

        uploaded = upload_products(business_id, headers)
        batch_id = uploaded["id"]
        age_batch(batch_id)

        path, _, _ = get_batch_and_path(
            batch_id,
            business_id,
            tmp_path,
        )
        assert path.exists()

        with SessionLocal() as db:
            result = cleanup_expired_import_files(
                db,
                storage_root=tmp_path,
                retention_days=30,
                dry_run=False,
            )

        assert result.files_deleted == 1
        assert result.expired_batches == 1
        assert result.failed == 0
        assert not path.exists()

        with SessionLocal() as db:
            batch = db.get(ImportBatch, uuid.UUID(batch_id))
            assert batch is not None
            assert batch.status == "failed"
            assert batch.source_file_deleted_at is not None

            issues = db.execute(
                select(ImportIssue).where(
                    ImportIssue.batch_id == batch.id,
                    ImportIssue.issue_code == "source_file_retention_expired",
                )
            ).scalars().all()

            assert len(issues) == 1
            assert issues[0].severity == "warning"

        # The history endpoint continues working after file deletion.
        history = client.get(
            f"/api/v1/businesses/{business_id}/imports/{batch_id}",
            headers=headers,
        )
        assert history.status_code == 200
        assert history.json()["status"] == "failed"

    finally:
        cleanup([owner_id], business_ids)


def test_recent_validated_batch_is_not_cleaned(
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

        uploaded = upload_products(business_id, headers)
        path, status_before, _ = get_batch_and_path(
            uploaded["id"],
            business_id,
            tmp_path,
        )

        with SessionLocal() as db:
            result = cleanup_expired_import_files(
                db,
                storage_root=tmp_path,
                retention_days=30,
            )

        assert result.candidates == 0
        assert result.files_deleted == 0
        assert path.is_file()

        _, status_after, deleted_at = get_batch_and_path(
            uploaded["id"],
            business_id,
            tmp_path,
        )
        assert status_before == "validated"
        assert status_after == "validated"
        assert deleted_at is None

    finally:
        cleanup([owner_id], business_ids)


def test_missing_expired_file_is_marked_deleted_idempotently(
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

        uploaded = upload_products(business_id, headers)
        batch_id = uploaded["id"]
        age_batch(batch_id)

        path, _, _ = get_batch_and_path(
            batch_id,
            business_id,
            tmp_path,
        )
        path.unlink()

        with SessionLocal() as db:
            result = cleanup_expired_import_files(
                db,
                storage_root=tmp_path,
                retention_days=30,
            )

        assert result.files_deleted == 0
        assert result.files_already_missing == 1
        assert result.expired_batches == 1
        assert result.failed == 0

        _, final_status, deleted_at = get_batch_and_path(
            batch_id,
            business_id,
            tmp_path,
        )
        assert final_status == "failed"
        assert deleted_at is not None

    finally:
        cleanup([owner_id], business_ids)


def test_imported_batch_cleanup_retries_without_deleting_business_records(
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

        uploaded = upload_products(business_id, headers)
        batch_id = uploaded["id"]

        confirmation = client.post(
            f"/api/v1/businesses/{business_id}/imports/{batch_id}/confirm",
            headers=headers,
        )
        assert confirmation.status_code == 200

        with SessionLocal() as db:
            batch = db.get(ImportBatch, uuid.UUID(batch_id))
            assert batch.status == "imported"
            assert batch.source_file_deleted_at is not None

            storage_key = batch.storage_key

            # Simulate an old incomplete cleanup by restoring the file
            # and resetting its cleanup marker.
            db.execute(
                update(ImportBatch)
                .where(ImportBatch.id == uuid.UUID(batch_id))
                .values(source_file_deleted_at=None)
            )
            db.commit()

        path = get_stored_file_path(
            uuid.UUID(business_id),
            storage_key,
            tmp_path,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(
            b"sku,product_name,selling_price\nR001,Milk,50.00\n"
        )

        with SessionLocal() as db:
            result = cleanup_expired_import_files(
                db,
                storage_root=tmp_path,
                retention_days=30,
            )

        assert result.candidates == 1
        assert result.files_deleted == 1
        assert not path.exists()

        with SessionLocal() as db:
            batch = db.get(ImportBatch, uuid.UUID(batch_id))
            assert batch.status == "imported"
            assert batch.source_file_deleted_at is not None

            products = db.execute(
                select(Product).where(
                    Product.business_id == uuid.UUID(business_id)
                )
            ).scalars().all()
            assert len(products) == 1
            assert products[0].sku == "R001"

    finally:
        cleanup([owner_id], business_ids)
