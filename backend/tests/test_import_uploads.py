from conftest import register_verified
import hashlib
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.config import settings
from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    ImportIssue,
    User,
)
from app.db.session import SessionLocal
from app.main import app
from app.services.ingestion.file_storage import get_stored_file_path
import app.services.ingestion.file_storage as storage_module

client = TestClient(app)


def create_user():
    email = f"import-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Import Test User",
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


def create_business(owner_headers):
    response = client.post(
        "/api/v1/businesses/",
        headers=owner_headers,
        json={
            "name": f"Import Test Store {uuid.uuid4().hex[:8]}",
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


def cleanup(user_ids, business_ids):
    with SessionLocal() as db:
        if business_ids:
            db.execute(
                delete(Business).where(
                    Business.id.in_(business_ids)
                )
            )
        if user_ids:
            db.execute(
                delete(User).where(
                    User.id.in_(user_ids)
                )
            )
        db.commit()


def upload_file(business_id, headers, filename, content, dataset="products"):
    return client.post(
        f"/api/v1/businesses/{business_id}/imports",
        headers=headers,
        data={"dataset_type": dataset},
        files={
            "file": (
                filename,
                content,
                "text/csv",
            )
        },
    )


def test_owner_can_upload_csv_and_create_import_batch(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    business_ids = []

    content = (
        b"sku,product_name,selling_price\n"
        b"P001,Milk,50.00\n"
    )

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = upload_file(
            business_id,
            owner_headers,
            "products.csv",
            content,
        )

        assert response.status_code == 201

        payload = response.json()
        assert payload["dataset_type"] == "products"
        assert payload["original_filename"] == "products.csv"
        assert payload["file_size_bytes"] == len(content)
        assert payload["file_sha256"] == hashlib.sha256(content).hexdigest()
        assert payload["status"] == "validated"
        assert payload["can_import"] is True
        assert payload["total_rows"] == 1
        assert payload["valid_rows"] == 1
        assert payload["invalid_rows"] == 0
        assert len(payload["preview_rows"]) == 1
        assert "storage_key" not in payload

        batch_id = uuid.UUID(payload["id"])

        with SessionLocal() as db:
            batch = db.get(ImportBatch, batch_id)
            assert batch is not None
            assert str(batch.business_id) == business_id
            assert str(batch.uploaded_by_user_id) == owner_id
            storage_key = batch.storage_key

        saved_path = get_stored_file_path(
            uuid.UUID(business_id),
            storage_key,
            tmp_path,
        )
        assert saved_path.is_file()
        assert saved_path.read_bytes() == content

    finally:
        cleanup([owner_id], business_ids)


def test_manager_and_analyst_can_upload(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    manager_id, manager_headers = create_user()
    analyst_id, analyst_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        add_member(business_id, manager_id, "manager")
        add_member(business_id, analyst_id, "analyst")

        manager_response = upload_file(
            business_id,
            manager_headers,
            "manager-products.csv",
            b"sku,product_name,selling_price\nM001,Soap,30.00\n",
        )
        analyst_response = upload_file(
            business_id,
            analyst_headers,
            "analyst-products.csv",
            b"sku,product_name,selling_price\nA001,Rice,70.00\n",
        )

        assert manager_response.status_code == 201
        assert analyst_response.status_code == 201

    finally:
        cleanup(
            [owner_id, manager_id, analyst_id],
            business_ids,
        )


def test_viewer_and_non_member_cannot_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    viewer_id, viewer_headers = create_user()
    stranger_id, stranger_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        add_member(business_id, viewer_id, "viewer")

        viewer_response = upload_file(
            business_id,
            viewer_headers,
            "viewer.csv",
            b"sku,product_name,selling_price\nV001,Tea,20.00\n",
        )
        stranger_response = upload_file(
            business_id,
            stranger_headers,
            "stranger.csv",
            b"sku,product_name,selling_price\nS001,Coffee,40.00\n",
        )

        assert viewer_response.status_code == 403
        assert stranger_response.status_code == 404

        assert not tmp_path.exists() or list(tmp_path.rglob("*")) == []

    finally:
        cleanup(
            [owner_id, viewer_id, stranger_id],
            business_ids,
        )


def test_upload_requires_authentication():
    business_id = str(uuid.uuid4())

    response = client.post(
        f"/api/v1/businesses/{business_id}/imports",
        data={"dataset_type": "products"},
        files={"file": ("products.csv", b"sku\nP001\n", "text/csv")},
    )

    assert response.status_code == 401


def test_duplicate_file_is_rejected_and_temporary_copy_removed(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    business_ids = []

    content = b"sku,product_name,selling_price\nP001,Milk,50.00\n"

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        first = upload_file(
            business_id,
            owner_headers,
            "first.csv",
            content,
        )
        second = upload_file(
            business_id,
            owner_headers,
            "second.csv",
            content,
        )

        assert first.status_code == 201
        assert second.status_code == 409

        with SessionLocal() as db:
            batches = db.execute(
                select(ImportBatch).where(
                    ImportBatch.business_id == uuid.UUID(business_id)
                )
            ).scalars().all()

            assert len(batches) == 1

        stored_files = list(
            (tmp_path / business_id).glob("*")
        )
        assert len(stored_files) == 1

    finally:
        cleanup([owner_id], business_ids)


def test_invalid_empty_and_oversized_uploads_are_rejected(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        unsupported = upload_file(
            business_id,
            owner_headers,
            "legacy.xls",
            b"not supported",
        )
        assert unsupported.status_code == 415

        empty = upload_file(
            business_id,
            owner_headers,
            "empty.csv",
            b"",
        )
        assert empty.status_code == 400

        monkeypatch.setattr(
            storage_module,
            "MAX_UPLOAD_BYTES",
            4,
        )

        oversized = upload_file(
            business_id,
            owner_headers,
            "large.csv",
            b"12345",
        )
        assert oversized.status_code == 413

        with SessionLocal() as db:
            batches = db.execute(
                select(ImportBatch).where(
                    ImportBatch.business_id == uuid.UUID(business_id)
                )
            ).scalars().all()
            assert batches == []

        business_directory = tmp_path / business_id
        assert not business_directory.exists() or list(
            business_directory.iterdir()
        ) == []

    finally:
        cleanup([owner_id], business_ids)


def test_invalid_dataset_type_is_rejected_without_storing_file(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = upload_file(
            business_id,
            owner_headers,
            "unknown.csv",
            b"some,data\n1,2\n",
            dataset="customers",
        )

        assert response.status_code == 422
        assert list(tmp_path.iterdir()) == []

    finally:
        cleanup([owner_id], business_ids)


def test_invalid_rows_create_invalid_batch_and_persist_issue_metadata(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        content = (
            b"sku,product_name,selling_price\n"
            b"P001,Milk,-50.00\n"
        )

        response = upload_file(
            business_id,
            owner_headers,
            "invalid-products.csv",
            content,
        )

        assert response.status_code == 201

        payload = response.json()
        assert payload["status"] == "invalid"
        assert payload["can_import"] is False
        assert payload["total_rows"] == 1
        assert payload["valid_rows"] == 0
        assert payload["invalid_rows"] == 1
        assert payload["error_count"] == 1

        issue = payload["issues"][0]
        assert issue["severity"] == "error"
        assert issue["column_name"] == "selling_price"
        assert issue["issue_code"] == "invalid_decimal"
        assert "-50.00" not in issue["message"]

        with SessionLocal() as db:
            batch_id = uuid.UUID(payload["id"])
            batch = db.get(ImportBatch, batch_id)
            assert batch is not None
            assert batch.status == "invalid"

            issues = db.execute(
                select(ImportIssue).where(
                    ImportIssue.batch_id == batch_id
                )
            ).scalars().all()

            assert len(issues) == 1
            assert issues[0].column_name == "selling_price"
            assert issues[0].severity == "error"

    finally:
        cleanup([owner_id], business_ids)


def test_unreadable_csv_creates_invalid_batch_with_file_issue(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "UPLOAD_STORAGE_DIR", tmp_path)

    owner_id, owner_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = upload_file(
            business_id,
            owner_headers,
            "malformed.csv",
            b"\xff\xfe\xfa",
        )

        assert response.status_code == 201

        payload = response.json()
        assert payload["status"] == "invalid"
        assert payload["can_import"] is False
        assert payload["error_count"] == 1
        assert payload["issues"][0]["issue_code"] == "file_parse_error"

        with SessionLocal() as db:
            batch = db.get(ImportBatch, uuid.UUID(payload["id"]))
            assert batch is not None
            assert batch.status == "invalid"

    finally:
        cleanup([owner_id], business_ids)
