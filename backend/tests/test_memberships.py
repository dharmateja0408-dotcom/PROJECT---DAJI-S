from conftest import register_verified
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import Business, BusinessMembership, User
from app.db.session import SessionLocal
from app.main import app

client = TestClient(app)


def create_user():
    email = f"member-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    response = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Membership Test User",
            "password": password,
        },
    )

    assert response.status_code == 201
    user_id = response.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login.status_code == 200

    return email, user_id, {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }


def create_business(owner_headers):
    response = client.post(
        "/api/v1/businesses/",
        headers=owner_headers,
        json={
            "name": f"Membership Store {uuid.uuid4().hex[:8]}",
            "business_type": "supermarket",
        },
    )

    assert response.status_code == 201

    return response.json()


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


def test_owner_can_add_and_list_member():
    owner_email, owner_id, owner_headers = create_user()
    member_email, member_id, _ = create_user()

    business_ids = []

    try:
        business = create_business(owner_headers)
        business_ids.append(business["id"])

        business_id = business["id"]

        added = client.post(
            f"/api/v1/businesses/{business_id}/memberships",
            headers=owner_headers,
            json={
                "email": member_email,
                "role": "analyst",
            },
        )

        assert added.status_code == 201
        assert added.json()["email"] == member_email
        assert added.json()["role"] == "analyst"
        assert added.json()["is_active"] is True

        listing = client.get(
            f"/api/v1/businesses/{business_id}/memberships",
            headers=owner_headers,
        )

        assert listing.status_code == 200

        members = listing.json()
        assert len(members) == 2

        assert {member["role"] for member in members} == {
            "owner",
            "analyst",
        }

    finally:
        cleanup(
            [owner_id, member_id],
            business_ids,
        )


def test_non_owner_cannot_manage_members():
    owner_email, owner_id, owner_headers = create_user()
    manager_email, manager_id, manager_headers = create_user()
    target_email, target_id, _ = create_user()

    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        added = client.post(
            f"/api/v1/businesses/{business_id}/memberships",
            headers=owner_headers,
            json={
                "email": manager_email,
                "role": "manager",
            },
        )

        assert added.status_code == 201

        attempt = client.post(
            f"/api/v1/businesses/{business_id}/memberships",
            headers=manager_headers,
            json={
                "email": target_email,
                "role": "viewer",
            },
        )

        assert attempt.status_code == 403

    finally:
        cleanup(
            [owner_id, manager_id, target_id],
            business_ids,
        )


def test_owner_role_cannot_be_assigned():
    owner_email, owner_id, owner_headers = create_user()
    member_email, member_id, _ = create_user()

    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.post(
            f"/api/v1/businesses/{business_id}/memberships",
            headers=owner_headers,
            json={
                "email": member_email,
                "role": "owner",
            },
        )

        assert response.status_code == 422

    finally:
        cleanup(
            [owner_id, member_id],
            business_ids,
        )


def test_deactivated_membership_is_rejected():
    owner_email, owner_id, owner_headers = create_user()
    member_email, member_id, member_headers = create_user()

    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)

        added = client.post(
            f"/api/v1/businesses/{business_id}/memberships",
            headers=owner_headers,
            json={
                "email": member_email,
                "role": "viewer",
            },
        )

        assert added.status_code == 201
        membership_id = added.json()["id"]

        removed = client.delete(
            f"/api/v1/businesses/{business_id}/memberships/{membership_id}",
            headers=owner_headers,
        )

        assert removed.status_code == 200
        assert removed.json()["is_active"] is False

        access = client.get(
            f"/api/v1/businesses/{business_id}",
            headers=member_headers,
        )

        assert access.status_code == 404

    finally:
        cleanup(
            [owner_id, member_id],
            business_ids,
        )
