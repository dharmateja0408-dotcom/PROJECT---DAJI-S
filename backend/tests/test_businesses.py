from conftest import register_verified
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db.models import Business, User
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)


def create_authenticated_user():
    email = f"business-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Business Test User",
            "password": password,
        },
    )

    assert registration.status_code == 201

    user_id = registration.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    return user_id, {
        "Authorization": f"Bearer {token}"
    }


def cleanup_test_data(user_ids, business_ids):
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


def test_create_business_assigns_owner():
    user_id, headers = create_authenticated_user()
    business_ids = []

    try:
        response = client.post(
            "/api/v1/businesses/",
            headers=headers,
            json={
                "name": "GreenBasket Store",
                "business_type": "supermarket",
                "timezone": "Asia/Kolkata",
            },
        )

        assert response.status_code == 201

        data = response.json()
        business_ids.append(data["id"])

        assert data["name"] == "GreenBasket Store"
        assert data["membership_role"] == "owner"

    finally:
        cleanup_test_data([user_id], business_ids)


def test_user_can_only_list_own_businesses():
    owner_id, owner_headers = create_authenticated_user()
    other_id, other_headers = create_authenticated_user()
    business_ids = []

    try:
        created = client.post(
            "/api/v1/businesses/",
            headers=owner_headers,
            json={
                "name": "Owner Supermarket",
                "business_type": "supermarket",
            },
        )

        assert created.status_code == 201
        business_id = created.json()["id"]
        business_ids.append(business_id)

        owner_list = client.get(
            "/api/v1/businesses/",
            headers=owner_headers,
        )

        other_list = client.get(
            "/api/v1/businesses/",
            headers=other_headers,
        )

        assert owner_list.status_code == 200
        assert len(owner_list.json()) == 1

        assert other_list.status_code == 200
        assert other_list.json() == []

    finally:
        cleanup_test_data(
            [owner_id, other_id],
            business_ids,
        )


def test_user_cannot_access_another_business():
    owner_id, owner_headers = create_authenticated_user()
    other_id, other_headers = create_authenticated_user()
    business_ids = []

    try:
        created = client.post(
            "/api/v1/businesses/",
            headers=owner_headers,
            json={
                "name": "Private Supermarket",
                "business_type": "supermarket",
            },
        )

        assert created.status_code == 201
        business_id = created.json()["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}",
            headers=other_headers,
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_id, other_id],
            business_ids,
        )


def test_business_creation_requires_authentication():
    response = client.post(
        "/api/v1/businesses/",
        json={
            "name": "Unauthorized Store",
            "business_type": "supermarket",
        },
    )

    assert response.status_code == 401
