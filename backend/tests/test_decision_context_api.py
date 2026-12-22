from conftest import register_verified
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import Business, BusinessMembership, User
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)


@pytest.fixture
def decision_api_context():
    user_ids = []
    business_ids = []

    def create_user(label):
        email = f"decision-{label}-{uuid.uuid4().hex}@example.com"
        password = "SecurePassword123!"

        registration = register_verified(client,
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": f"Decision Test {label}",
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

        return {
            "id": user_id,
            "email": email,
            "headers": {
                "Authorization": f"Bearer {login.json()['access_token']}"
            },
        }

    owner = create_user("owner")

    business_response = client.post(
        "/api/v1/businesses/",
        headers=owner["headers"],
        json={
            "name": f"Decision Store {uuid.uuid4().hex[:8]}",
            "business_type": "supermarket",
            "timezone": "Asia/Kolkata",
        },
    )
    assert business_response.status_code == 201, business_response.text

    business = business_response.json()
    business_ids.append(business["id"])

    members = {"owner": owner}

    for role in ("manager", "analyst", "viewer"):
        member = create_user(role)

        added = client.post(
            f"/api/v1/businesses/{business['id']}/memberships",
            headers=owner["headers"],
            json={
                "email": member["email"],
                "role": role,
            },
        )
        assert added.status_code == 201, added.text
        members[role] = member

    outsider = create_user("outsider")

    yield {
        "business": business,
        "members": members,
        "outsider": outsider,
    }

    with SessionLocal() as db:
        business_uuids = [
            uuid.UUID(value) for value in business_ids
        ]
        user_uuids = [
            uuid.UUID(value) for value in user_ids
        ]

        if business_uuids:
            db.execute(
                delete(BusinessMembership).where(
                    BusinessMembership.business_id.in_(business_uuids)
                )
            )
            db.execute(
                delete(Business).where(
                    Business.id.in_(business_uuids)
                )
            )

        if user_uuids:
            db.execute(
                delete(User).where(User.id.in_(user_uuids))
            )

        db.commit()


def decision_context_request(business_id, headers, **params):
    return client.get(
        f"/api/v1/businesses/{business_id}/decisions/context",
        headers=headers,
        params=params,
    )


def test_all_business_roles_can_read_decision_context(
    decision_api_context,
):
    business = decision_api_context["business"]
    members = decision_api_context["members"]

    for role in ("owner", "manager", "analyst", "viewer"):
        response = decision_context_request(
            business["id"],
            members[role]["headers"],
        )

        assert response.status_code == 200, (
            f"{role} received {response.status_code}: {response.text}"
        )

        data = response.json()

        assert data["business_id"] == business["id"]
        assert data["business_name"] == business["name"]
        assert data["business_type"] == "supermarket"

        assert data["period"]["timezone"] == "Asia/Kolkata"
        assert data["period"]["lookback_days"] == 90

        assert data["sentiment"]["analysis_scope"] == (
            "all_available_history"
        )

        assert set(data["data_quality"]) == {
            "overall_status",
            "sales",
            "inventory",
            "customer",
            "sentiment",
            "availability",
            "predictive",
            "market",
        }


def test_non_member_cannot_read_decision_context(
    decision_api_context,
):
    business = decision_api_context["business"]
    outsider = decision_api_context["outsider"]

    response = decision_context_request(
        business["id"],
        outsider["headers"],
    )

    assert response.status_code == 404


def test_unauthenticated_user_cannot_read_decision_context(
    decision_api_context,
):
    business = decision_api_context["business"]

    response = client.get(
        f"/api/v1/businesses/{business['id']}/decisions/context"
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("params", "expected_status"),
    [
        ({"lookback_days": 27}, 422),
        ({"lookback_days": 366}, 422),
        ({"horizon_days": 0}, 422),
        ({"horizon_days": 29}, 422),
    ],
)
def test_decision_context_rejects_invalid_query_parameters(
    decision_api_context,
    params,
    expected_status,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    response = decision_context_request(
        business["id"],
        owner["headers"],
        **params,
    )

    assert response.status_code == expected_status


def decision_recommendations_request(business_id, headers, **params):
    return client.get(
        f"/api/v1/businesses/{business_id}/decisions/recommendations",
        headers=headers,
        params=params,
    )


def test_all_business_roles_can_read_decision_recommendations(
    decision_api_context,
):
    business = decision_api_context["business"]
    members = decision_api_context["members"]

    for role in ("owner", "manager", "analyst", "viewer"):
        response = decision_recommendations_request(
            business["id"],
            members[role]["headers"],
        )

        assert response.status_code == 200, (
            f"{role} received {response.status_code}: {response.text}"
        )

        data = response.json()

        assert data["business_id"] == business["id"]
        assert data["business_name"] == business["name"]
        assert data["rule_engine_version"] == "0.1.0"
        assert data["recommendation_count"] == len(
            data["recommendations"]
        )

        for recommendation in data["recommendations"]:
            assert recommendation["recommendation_id"]
            assert recommendation["rule_id"]
            assert recommendation["evidence"]
            assert recommendation["recommended_action"]


def test_non_member_cannot_read_decision_recommendations(
    decision_api_context,
):
    business = decision_api_context["business"]
    outsider = decision_api_context["outsider"]

    response = decision_recommendations_request(
        business["id"],
        outsider["headers"],
    )

    assert response.status_code == 404


def test_unauthenticated_user_cannot_read_decision_recommendations(
    decision_api_context,
):
    business = decision_api_context["business"]

    response = client.get(
        f"/api/v1/businesses/{business['id']}/decisions/recommendations"
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("params", "expected_status"),
    [
        ({"lookback_days": 27}, 422),
        ({"lookback_days": 366}, 422),
        ({"horizon_days": 0}, 422),
        ({"horizon_days": 29}, 422),
    ],
)
def test_recommendations_reject_invalid_query_parameters(
    decision_api_context,
    params,
    expected_status,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    response = decision_recommendations_request(
        business["id"],
        owner["headers"],
        **params,
    )

    assert response.status_code == expected_status
