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
    CustomerFeedback,
    ImportBatch,
    User,
)
from app.db.session import SessionLocal
from app.main import app


client = TestClient(app)
BUSINESS_ZONE = ZoneInfo("Asia/Kolkata")


def create_user():
    email = f"customer-intelligence-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Customer Intelligence Test User",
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
            "name": f"Customer Test Store {uuid.uuid4().hex[:8]}",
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


def seed_feedback(business_id):
    business_uuid = uuid.UUID(business_id)

    with SessionLocal() as db:
        batch = ImportBatch(
            business_id=business_uuid,
            dataset_type="feedback",
            original_filename="test-feedback.csv",
            storage_key=f"{uuid.uuid4().hex}.csv",
            file_size_bytes=1,
            file_sha256=sha256(uuid.uuid4().bytes).hexdigest(),
            status="imported",
            total_rows=3,
            valid_rows=3,
        )
        db.add(batch)
        db.flush()

        rows = [
            (
                "FB-001",
                17,
                9,
                5,
                "Excellent product quality and friendly service",
                "In-store",
            ),
            (
                "FB-002",
                17,
                11,
                2,
                "The product was expensive and delivery was late",
                "Online",
            ),
            (
                "FB-003",
                18,
                10,
                4,
                "Good shopping experience with reasonable prices",
                "In-store",
            ),
        ]

        for row_number, row in enumerate(rows, start=2):
            (
                feedback_id,
                day,
                hour,
                rating,
                review_text,
                channel,
            ) = row

            db.add(
                CustomerFeedback(
                    business_id=business_uuid,
                    import_batch_id=batch.id,
                    source_row_number=row_number,
                    feedback_id=feedback_id,
                    submitted_at=datetime(
                        2026,
                        12,
                        day,
                        hour,
                        0,
                        tzinfo=BUSINESS_ZONE,
                    ),
                    rating=rating,
                    review_text=review_text,
                    channel=channel,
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
                delete(CustomerFeedback).where(
                    CustomerFeedback.business_id.in_(business_uuids)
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


def test_owner_gets_customer_intelligence_summary():
    user_id, headers = create_user()
    user_ids = [user_id]
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert data["timezone"] == "Asia/Kolkata"
        assert data["total_reviews"] == 3
        assert Decimal(data["average_rating"]) == Decimal("3.67")

        distribution = data["rating_distribution"]
        assert [item["rating"] for item in distribution] == [1, 2, 3, 4, 5]
        assert [item["review_count"] for item in distribution] == [0, 1, 0, 1, 1]
        assert [
            Decimal(item["percentage"]) for item in distribution
        ] == [
            Decimal("0.00"),
            Decimal("33.33"),
            Decimal("0.00"),
            Decimal("33.33"),
            Decimal("33.33"),
        ]

        daily = data["daily_feedback"]
        assert [
            item["feedback_date"] for item in daily
        ] == ["2026-12-17", "2026-12-18"]
        assert [item["review_count"] for item in daily] == [2, 1]
        assert [
            Decimal(item["average_rating"]) for item in daily
        ] == [Decimal("3.50"), Decimal("4.00")]

        channels = data["channel_breakdown"]
        assert channels[0]["channel"] == "In-store"
        assert channels[0]["review_count"] == 2
        assert Decimal(channels[0]["average_rating"]) == Decimal("4.50")
        assert channels[1]["channel"] == "Online"
        assert channels[1]["review_count"] == 1
        assert Decimal(channels[1]["average_rating"]) == Decimal("2.00")

        assert data["recent_reviews"][0]["feedback_id"] == "FB-003"
        assert data["recent_reviews"][0]["rating"] == 4

    finally:
        cleanup(user_ids, business_ids)


def test_feedback_date_filters_use_business_local_dates():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=headers,
            params={
                "start_date": "2026-12-17",
                "end_date": "2026-12-17",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["total_reviews"] == 2
        assert Decimal(data["average_rating"]) == Decimal("3.50")
        assert [
            item["feedback_date"] for item in data["daily_feedback"]
        ] == ["2026-12-17"]

        next_day = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=headers,
            params={
                "start_date": "2026-12-18",
                "end_date": "2026-12-18",
            },
        )

        assert next_day.status_code == 200
        assert next_day.json()["total_reviews"] == 1
        assert Decimal(next_day.json()["average_rating"]) == Decimal("4.00")

    finally:
        cleanup([user_id], business_ids)


def test_viewer_can_read_customer_intelligence():
    owner_id, owner_headers = create_user()
    viewer_id, viewer_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)
        add_member(business_id, viewer_id, "viewer")

        response = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=viewer_headers,
        )

        assert response.status_code == 200
        assert response.json()["total_reviews"] == 3

    finally:
        cleanup([owner_id, viewer_id], business_ids)


def test_non_member_cannot_read_customer_intelligence():
    owner_id, owner_headers = create_user()
    outsider_id, outsider_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=outsider_headers,
        )

        assert response.status_code == 404

    finally:
        cleanup([owner_id, outsider_id], business_ids)


def test_empty_business_returns_zero_counts_and_no_average():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=headers,
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total_reviews"] == 0
        assert data["average_rating"] is None
        assert data["daily_feedback"] == []
        assert data["channel_breakdown"] == []
        assert data["recent_reviews"] == []
        assert [item["review_count"] for item in data["rating_distribution"]] == [
            0, 0, 0, 0, 0
        ]

    finally:
        cleanup([user_id], business_ids)


def test_invalid_feedback_date_range_returns_422():
    user_id, headers = create_user()
    business_ids = []

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)

        response = client.get(
            f"/api/v1/businesses/{business_id}/customers/feedback/summary",
            headers=headers,
            params={
                "start_date": "2026-12-18",
                "end_date": "2026-12-17",
            },
        )

        assert response.status_code == 422

    finally:
        cleanup([user_id], business_ids)
