from conftest import register_verified
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db.models import (
    Business,
    BusinessMembership,
    SalesCoverageDeclaration,
    User,
)
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)
BUSINESS_ZONE = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def coverage_context():
    user_ids = []
    business_ids = []

    def create_user():
        email = f"coverage-{uuid.uuid4().hex}@example.com"
        password = "SecurePassword123!"

        registration = register_verified(client,
            "/api/v1/auth/register",
            json={
                "email": email,
                "full_name": "Coverage Test User",
                "password": password,
            },
        )
        assert registration.status_code == 201

        user_id = registration.json()["id"]
        user_ids.append(user_id)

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
                "name": f"Coverage Store {uuid.uuid4().hex[:8]}",
                "business_type": "supermarket",
                "timezone": "Asia/Kolkata",
            },
        )
        assert response.status_code == 201

        business = response.json()
        business_ids.append(business["id"])
        return business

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

    yield {
        "create_user": create_user,
        "create_business": create_business,
        "add_member": add_member,
    }

    with SessionLocal() as db:
        business_uuids = [uuid.UUID(value) for value in business_ids]

        if business_uuids:
            db.execute(
                delete(SalesCoverageDeclaration).where(
                    SalesCoverageDeclaration.business_id.in_(business_uuids)
                )
            )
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

        if user_ids:
            db.execute(
                delete(User).where(
                    User.id.in_([uuid.UUID(value) for value in user_ids])
                )
            )

        db.commit()


def dates():
    today = datetime.now(BUSINESS_ZONE).date()
    return (today - timedelta(days=7), today - timedelta(days=1))


def declaration_payload(start_date=None, end_date=None):
    start, end = dates()
    return {
        "start_date": (start_date or start).isoformat(),
        "end_date": (end_date or end).isoformat(),
        "declaration_note": "Verified against complete POS records",
    }


def create_declaration(business_id, headers):
    response = client.post(
        f"/api/v1/businesses/{business_id}/sales/coverage",
        headers=headers,
        json=declaration_payload(),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_owner_can_declare_sales_coverage(coverage_context):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(),
    )

    assert response.status_code == 201, response.text

    data = response.json()
    assert data["business_id"] == business["id"]
    assert data["declared_by_user_id"] == user_id
    assert data["business_timezone"] == "Asia/Kolkata"
    assert data["revoked_at"] is None
    assert data["declaration_note"] == "Verified against complete POS records"


def test_manager_can_declare_sales_coverage(coverage_context):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)

    manager_id, manager_headers = coverage_context["create_user"]()
    coverage_context["add_member"](
        business["id"], manager_id, "manager"
    )

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=manager_headers,
        json=declaration_payload(),
    )

    assert response.status_code == 201
    assert response.json()["declared_by_user_id"] == manager_id


def test_overlapping_coverage_declarations_are_preserved(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()

    first = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(start, end),
    )
    second = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(
            start + timedelta(days=2),
            end,
        ),
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]

    history = client.get(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
    )

    assert history.status_code == 200
    assert len(history.json()) == 2


@pytest.mark.parametrize("role", ["analyst", "viewer"])
def test_analyst_and_viewer_can_read_coverage(
    coverage_context,
    role,
):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)
    create_declaration(business["id"], owner_headers)

    member_id, member_headers = coverage_context["create_user"]()
    coverage_context["add_member"](
        business["id"], member_id, role
    )

    response = client.get(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=member_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1


@pytest.mark.parametrize("role", ["analyst", "viewer"])
def test_analyst_and_viewer_cannot_declare_coverage(
    coverage_context,
    role,
):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)

    member_id, member_headers = coverage_context["create_user"]()
    coverage_context["add_member"](
        business["id"], member_id, role
    )

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=member_headers,
        json=declaration_payload(),
    )

    assert response.status_code == 403


def test_owner_can_revoke_and_history_is_preserved(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)

    declaration = create_declaration(business["id"], headers)

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration['id']}/revoke",
        headers=headers,
        json={"reason": "Historical sales file was incomplete"},
    )

    assert response.status_code == 200, response.text
    data = response.json()

    assert data["revoked_by_user_id"] == user_id
    assert data["revoked_at"] is not None
    assert data["revocation_reason"] == (
        "Historical sales file was incomplete"
    )

    history = client.get(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
    )

    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["revoked_at"] is not None

    repeated = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration['id']}/revoke",
        headers=headers,
        json={"reason": "Trying to revoke again"},
    )

    assert repeated.status_code == 409


def test_future_coverage_is_rejected(coverage_context):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    today = datetime.now(BUSINESS_ZONE).date()
    tomorrow = today + timedelta(days=1)

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(today, tomorrow),
    )

    assert response.status_code == 422


def test_reversed_coverage_dates_are_rejected(coverage_context):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    today = datetime.now(BUSINESS_ZONE).date()

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(
            today,
            today - timedelta(days=1),
        ),
    )

    assert response.status_code == 422


def test_blank_revocation_reason_is_rejected(coverage_context):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    declaration = create_declaration(business["id"], headers)

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration['id']}/revoke",
        headers=headers,
        json={"reason": "   "},
    )

    assert response.status_code == 422


def test_non_member_cannot_read_another_business_coverage(
    coverage_context,
):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)
    create_declaration(business["id"], owner_headers)

    outsider_id, outsider_headers = coverage_context["create_user"]()

    response = client.get(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=outsider_headers,
    )

    assert response.status_code == 404


def test_non_member_cannot_revoke_another_business_declaration(
    coverage_context,
):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)
    declaration = create_declaration(business["id"], owner_headers)

    outsider_id, outsider_headers = coverage_context["create_user"]()

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration['id']}/revoke",
        headers=outsider_headers,
        json={"reason": "Unauthorized test"},
    )

    assert response.status_code == 404


def test_viewer_cannot_revoke_coverage(coverage_context):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)
    declaration = create_declaration(business["id"], owner_headers)

    viewer_id, viewer_headers = coverage_context["create_user"]()
    coverage_context["add_member"](
        business["id"], viewer_id, "viewer"
    )

    response = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration['id']}/revoke",
        headers=viewer_headers,
        json={"reason": "Viewer should not revoke"},
    )

    assert response.status_code == 403


def coverage_summary(business_id, headers, start, end):
    return client.get(
        f"/api/v1/businesses/{business_id}/sales/coverage/summary",
        headers=headers,
        params={
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        },
    )


def test_consecutive_declarations_provide_complete_coverage(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()
    midpoint = start + timedelta(days=3)

    first = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(start, midpoint),
    )
    second = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(
            midpoint + timedelta(days=1),
            end,
        ),
    )

    assert first.status_code == 201
    assert second.status_code == 201

    result = coverage_summary(
        business["id"], headers, start, end
    )

    assert result.status_code == 200
    data = result.json()
    assert data["is_complete"] is True
    assert len(data["covered_ranges"]) == 1
    assert data["covered_ranges"][0]["start_date"] == start.isoformat()
    assert data["covered_ranges"][0]["end_date"] == end.isoformat()
    assert data["missing_ranges"] == []


def test_missing_day_is_reported_as_exact_coverage_gap(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()
    gap = start + timedelta(days=3)

    first = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(
            start,
            gap - timedelta(days=1),
        ),
    )
    second = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage",
        headers=headers,
        json=declaration_payload(
            gap + timedelta(days=1),
            end,
        ),
    )

    assert first.status_code == 201
    assert second.status_code == 201

    result = coverage_summary(
        business["id"], headers, start, end
    )

    assert result.status_code == 200
    data = result.json()
    assert data["is_complete"] is False
    assert data["missing_ranges"] == [{
        "start_date": gap.isoformat(),
        "end_date": gap.isoformat(),
    }]


def test_overlapping_ranges_are_merged(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()
    midpoint = start + timedelta(days=4)

    for first, last in [
        (start, midpoint),
        (midpoint - timedelta(days=1), end),
    ]:
        response = client.post(
            f"/api/v1/businesses/{business['id']}/sales/coverage",
            headers=headers,
            json=declaration_payload(first, last),
        )
        assert response.status_code == 201

    result = coverage_summary(
        business["id"], headers, start, end
    )

    assert result.status_code == 200
    assert result.json()["is_complete"] is True
    assert len(result.json()["covered_ranges"]) == 1


def test_revoked_declaration_does_not_count_as_coverage(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()

    declaration = create_declaration(business["id"], headers)

    revoked = client.post(
        f"/api/v1/businesses/{business['id']}/sales/coverage/"
        f"{declaration['id']}/revoke",
        headers=headers,
        json={"reason": "Source records were found incomplete"},
    )
    assert revoked.status_code == 200

    result = coverage_summary(
        business["id"], headers, start, end
    )

    assert result.status_code == 200
    data = result.json()
    assert data["is_complete"] is False
    assert data["active_declaration_count"] == 0
    assert data["covered_ranges"] == []
    assert data["missing_ranges"] == [{
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }]


def test_old_timezone_declaration_does_not_count_after_timezone_change(
    coverage_context,
):
    from app.db.models import Business

    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()

    declaration = create_declaration(business["id"], headers)

    with SessionLocal() as db:
        stored_business = db.get(Business, uuid.UUID(business["id"]))
        stored_business.timezone = "UTC"
        db.commit()

    result = coverage_summary(
        business["id"], headers, start, end
    )

    assert result.status_code == 200
    data = result.json()
    assert data["is_complete"] is False
    assert data["timezone_mismatch_count"] == 1
    assert data["declarations_used_count"] == 0
    assert data["covered_ranges"] == []


def test_coverage_summary_rejects_reversed_date_range(
    coverage_context,
):
    user_id, headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](headers)
    start, end = dates()

    result = coverage_summary(
        business["id"], headers, end, start
    )

    assert result.status_code == 422


def test_non_member_cannot_read_coverage_summary(
    coverage_context,
):
    owner_id, owner_headers = coverage_context["create_user"]()
    business = coverage_context["create_business"](owner_headers)

    outsider_id, outsider_headers = coverage_context["create_user"]()
    start, end = dates()

    result = coverage_summary(
        business["id"], outsider_headers, start, end
    )

    assert result.status_code == 404
