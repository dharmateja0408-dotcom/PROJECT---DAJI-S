from conftest import register_verified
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

client = TestClient(app)


def create_user():
    email = f"history-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Import History User",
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
            "name": f"History Store {uuid.uuid4().hex[:8]}",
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


def upload(headers, business_id, filename, content):
    return client.post(
        f"/api/v1/businesses/{business_id}/imports",
        headers=headers,
        data={"dataset_type": "products"},
        files={"file": (filename, content, "text/csv")},
    )


def cleanup(user_ids, business_ids):
    with SessionLocal() as db:
        business_uuids = [
            uuid.UUID(item) for item in business_ids
        ]

        if business_uuids:
            batch_ids = select(ImportBatch.id).where(
                ImportBatch.business_id.in_(business_uuids)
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
                    User.id.in_(
                        [uuid.UUID(item) for item in user_ids]
                    )
                )
            )

        db.commit()


def test_owner_can_list_history_and_read_details(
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

        uploaded = upload(
            headers,
            business_id,
            "products.csv",
            b"sku,product_name,selling_price\nP001,Milk,50.00\n",
        )
        assert uploaded.status_code == 201

        batch_id = uploaded.json()["id"]

        listing = client.get(
            f"/api/v1/businesses/{business_id}/imports",
            headers=headers,
        )
        assert listing.status_code == 200
        assert len(listing.json()) == 1
        assert listing.json()[0]["id"] == batch_id

        detail = client.get(
            f"/api/v1/businesses/{business_id}/imports/{batch_id}",
            headers=headers,
        )
        assert detail.status_code == 200

        payload = detail.json()
        assert payload["dataset_type"] == "products"
        assert payload["status"] == "validated"
        assert payload["total_rows"] == 1
        assert "storage_key" not in payload

    finally:
        cleanup([owner_id], business_ids)


def test_viewer_can_read_history_and_details(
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

        uploaded = upload(
            owner_headers,
            business_id,
            "products.csv",
            b"sku,product_name,selling_price\nP002,Rice,70.00\n",
        )
        assert uploaded.status_code == 201

        batch_id = uploaded.json()["id"]

        listing = client.get(
            f"/api/v1/businesses/{business_id}/imports",
            headers=viewer_headers,
        )
        assert listing.status_code == 200
        assert len(listing.json()) == 1

        detail = client.get(
            f"/api/v1/businesses/{business_id}/imports/{batch_id}",
            headers=viewer_headers,
        )
        assert detail.status_code == 200

    finally:
        cleanup(
            [owner_id, viewer_id],
            business_ids,
        )


def test_non_member_cannot_read_business_history():
    owner_id, owner_headers = create_user()
    stranger_id, stranger_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        listing = client.get(
            f"/api/v1/businesses/{business_id}/imports",
            headers=stranger_headers,
        )
        assert listing.status_code == 404

        detail = client.get(
            f"/api/v1/businesses/{business_id}/imports/{uuid.uuid4()}",
            headers=stranger_headers,
        )
        assert detail.status_code == 404

    finally:
        cleanup(
            [owner_id, stranger_id],
            business_ids,
        )


def test_history_pagination_and_limits(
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

        first = upload(
            headers,
            business_id,
            "first.csv",
            b"sku,product_name,selling_price\nP101,Milk,50.00\n",
        )
        second = upload(
            headers,
            business_id,
            "second.csv",
            b"sku,product_name,selling_price\nP102,Rice,70.00\n",
        )

        assert first.status_code == 201
        assert second.status_code == 201

        page_one = client.get(
            f"/api/v1/businesses/{business_id}/imports?limit=1&offset=0",
            headers=headers,
        )
        page_two = client.get(
            f"/api/v1/businesses/{business_id}/imports?limit=1&offset=1",
            headers=headers,
        )

        assert page_one.status_code == 200
        assert page_two.status_code == 200
        assert len(page_one.json()) == 1
        assert len(page_two.json()) == 1
        assert page_one.json()[0]["id"] != page_two.json()[0]["id"]

        invalid_limit = client.get(
            f"/api/v1/businesses/{business_id}/imports?limit=101",
            headers=headers,
        )
        assert invalid_limit.status_code == 422

    finally:
        cleanup([owner_id], business_ids)


def test_details_return_persisted_validation_issues(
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

        uploaded = upload(
            headers,
            business_id,
            "invalid.csv",
            b"sku,product_name,selling_price\nP103,Milk,-10.00\n",
        )
        assert uploaded.status_code == 201
        assert uploaded.json()["status"] == "invalid"

        detail = client.get(
            f"/api/v1/businesses/{business_id}/imports/{uploaded.json()['id']}",
            headers=headers,
        )

        assert detail.status_code == 200
        payload = detail.json()
        assert payload["error_count"] >= 1
        assert any(
            issue["issue_code"] == "invalid_decimal"
            for issue in payload["issues"]
        )

    finally:
        cleanup([owner_id], business_ids)
