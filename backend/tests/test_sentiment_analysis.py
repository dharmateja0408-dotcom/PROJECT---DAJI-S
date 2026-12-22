from conftest import register_verified
import uuid
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.db.models import (
    Business,
    BusinessMembership,
    CustomerFeedback,
    ImportBatch,
    SentimentAnalysis,
    User,
)
from app.db.session import SessionLocal
from app.main import app
from app.schemas.sentiment import SentimentModelOutput
from app.services.ollama_sentiment import (
    OllamaOutputError,
    OllamaUnavailableError,
)
from app.services import sentiment_analysis as sentiment_service


client = TestClient(app)
BUSINESS_ZONE = ZoneInfo("Asia/Kolkata")


def create_user():
    email = f"sentiment-{uuid.uuid4().hex}@example.com"
    password = "SecurePassword123!"

    registration = register_verified(client,
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Sentiment Analytics Test User",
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
            "name": f"Sentiment Test Store {uuid.uuid4().hex[:8]}",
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
            original_filename="sentiment-test-feedback.csv",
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
                "SFB-001",
                17,
                9,
                5,
                "Excellent product quality and friendly service",
                "In-store",
            ),
            (
                "SFB-002",
                17,
                11,
                2,
                "The product was expensive and delivery was late",
                "Online",
            ),
            (
                "SFB-003",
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
                delete(SentimentAnalysis).where(
                    SentimentAnalysis.business_id.in_(business_uuids)
                )
            )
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


def fake_model_output(review_text):
    """Deterministic model substitute for automated tests."""
    text = review_text.casefold()

    if "expensive" in text:
        return SentimentModelOutput(
            overall_sentiment="mixed",
            confidence_level="high",
            aspects=[
                {
                    "aspect": "price",
                    "sentiment": "negative",
                    "evidence": "expensive",
                },
                {
                    "aspect": "delivery",
                    "sentiment": "negative",
                    "evidence": "delivery was late",
                },
                {
                    "aspect": "packaging",
                    "sentiment": "positive",
                    "evidence": "packaging was excellent",
                },
            ],
            main_complaint="The product was expensive and delivery was late.",
            main_appreciation="The packaging was excellent.",
            explanation=(
                "The review criticizes price and delivery "
                "while praising packaging."
            ),
        )

    if "affordable" in text:
        return SentimentModelOutput(
            overall_sentiment="positive",
            confidence_level="high",
            aspects=[
                {
                    "aspect": "price",
                    "sentiment": "positive",
                    "evidence": "affordable",
                },
                {
                    "aspect": "delivery",
                    "sentiment": "positive",
                    "evidence": "delivery was excellent",
                },
            ],
            main_complaint="",
            main_appreciation="The price was affordable and delivery was excellent.",
            explanation=(
                "The review praises affordability and delivery."
            ),
        )

    if "good shopping" in text:
        return SentimentModelOutput(
            overall_sentiment="positive",
            confidence_level="medium",
            aspects=[
                {
                    "aspect": "shopping experience",
                    "sentiment": "positive",
                    "evidence": "Good shopping experience",
                },
            ],
            main_complaint="",
            main_appreciation="Good shopping experience.",
            explanation="The review describes a good shopping experience.",
        )

    return SentimentModelOutput(
        overall_sentiment="positive",
        confidence_level="high",
        aspects=[
            {
                "aspect": "product quality",
                "sentiment": "positive",
                "evidence": "Excellent product quality",
            },
            {
                "aspect": "service",
                "sentiment": "positive",
                "evidence": "friendly service",
            },
        ],
        main_complaint="",
        main_appreciation="Excellent product quality and friendly service.",
        explanation="The review praises product quality and service.",
    )


def analyze_url(business_id):
    return (
        f"/api/v1/businesses/{business_id}/sentiment/analyze"
    )


def summary_url(business_id):
    return (
        f"/api/v1/businesses/{business_id}/sentiment/summary"
    )


def test_owner_can_analyze_and_read_persisted_results(monkeypatch):
    user_id, headers = create_user()
    business_ids = []
    calls = []

    def fake_analyze(review_text):
        calls.append(review_text)
        return fake_model_output(review_text)

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        fake_analyze,
    )

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 1},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["requested_limit"] == 1
        assert data["analyzed_count"] == 1
        assert data["cached_count"] == 0
        assert data["remaining_count"] == 2
        assert len(data["results"]) == 1
        assert data["results"][0]["feedback_id"] == "SFB-001"
        assert len(calls) == 1

        summary_response = client.get(
            summary_url(business_id),
            headers=headers,
        )

        assert summary_response.status_code == 200
        summary = summary_response.json()

        assert summary["total_reviews"] == 3
        assert summary["analyzed_reviews"] == 1
        assert summary["pending_reviews"] == 2

        distribution = {
            item["sentiment"]: item["review_count"]
            for item in summary["sentiment_distribution"]
        }

        assert distribution == {
            "positive": 1,
            "neutral": 0,
            "negative": 0,
            "mixed": 0,
        }

    finally:
        cleanup([user_id], business_ids)


def test_repeated_analysis_reuses_current_cached_results(monkeypatch):
    user_id, headers = create_user()
    business_ids = []
    calls = []

    def fake_analyze(review_text):
        calls.append(review_text)
        return fake_model_output(review_text)

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        fake_analyze,
    )

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)

        first = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 10},
        )

        assert first.status_code == 200
        assert first.json()["analyzed_count"] == 3
        assert first.json()["remaining_count"] == 0
        assert len(calls) == 3

        second = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 10},
        )

        assert second.status_code == 200
        data = second.json()

        assert data["analyzed_count"] == 0
        assert data["cached_count"] == 3
        assert data["remaining_count"] == 0
        assert data["results"] == []
        assert len(calls) == 3

        with SessionLocal() as db:
            count = db.scalar(
                select(func.count())
                .select_from(SentimentAnalysis)
                .where(
                    SentimentAnalysis.business_id
                    == uuid.UUID(business_id)
                )
            )
            assert count == 3

    finally:
        cleanup([user_id], business_ids)


def test_changed_review_text_triggers_reanalysis(monkeypatch):
    user_id, headers = create_user()
    business_ids = []
    calls = []

    def fake_analyze(review_text):
        calls.append(review_text)
        return fake_model_output(review_text)

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        fake_analyze,
    )

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_uuid = uuid.UUID(business_id)
        business_ids.append(business_id)
        seed_feedback(business_id)

        first = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 10},
        )
        assert first.status_code == 200
        assert first.json()["analyzed_count"] == 3

        with SessionLocal() as db:
            feedback = db.execute(
                select(CustomerFeedback).where(
                    CustomerFeedback.business_id == business_uuid,
                    CustomerFeedback.feedback_id == "SFB-001",
                )
            ).scalar_one()

            feedback.review_text = (
                "The product was affordable and delivery was excellent."
            )
            db.commit()

        second = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 1},
        )

        assert second.status_code == 200
        data = second.json()

        assert data["analyzed_count"] == 1
        assert data["cached_count"] == 2
        assert data["remaining_count"] == 0
        assert data["results"][0]["feedback_id"] == "SFB-001"
        assert data["results"][0]["overall_sentiment"] == "positive"
        assert len(calls) == 4

        expected_hash = sha256(
            b"The product was affordable and delivery was excellent."
        ).hexdigest()

        with SessionLocal() as db:
            analysis = db.execute(
                select(SentimentAnalysis).where(
                    SentimentAnalysis.business_id == business_uuid,
                    SentimentAnalysis.feedback_id == "SFB-001",
                )
            ).scalar_one()

            assert analysis.review_sha256 == expected_hash

            count = db.scalar(
                select(func.count())
                .select_from(SentimentAnalysis)
                .where(
                    SentimentAnalysis.business_id == business_uuid
                )
            )
            assert count == 3

    finally:
        cleanup([user_id], business_ids)


def test_viewer_can_read_summary_but_cannot_run_analysis(monkeypatch):
    owner_id, owner_headers = create_user()
    viewer_id, viewer_headers = create_user()
    business_ids = []

    def unexpected_model_call(_review_text):
        raise AssertionError("Viewer must not trigger model execution.")

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        unexpected_model_call,
    )

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)
        add_member(business_id, viewer_id, "viewer")

        summary = client.get(
            summary_url(business_id),
            headers=viewer_headers,
        )

        assert summary.status_code == 200
        assert summary.json()["total_reviews"] == 3
        assert summary.json()["analyzed_reviews"] == 0

        analyze = client.post(
            analyze_url(business_id),
            headers=viewer_headers,
        )

        assert analyze.status_code == 403

    finally:
        cleanup([owner_id, viewer_id], business_ids)


def test_non_member_cannot_read_sentiment_summary():
    owner_id, owner_headers = create_user()
    outsider_id, outsider_headers = create_user()
    business_ids = []

    try:
        business = create_business(owner_headers)
        business_id = business["id"]
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.get(
            summary_url(business_id),
            headers=outsider_headers,
        )

        assert response.status_code == 404

    finally:
        cleanup([owner_id, outsider_id], business_ids)


def test_unavailable_ollama_returns_503_without_saving(monkeypatch):
    user_id, headers = create_user()
    business_ids = []

    def unavailable(_review_text):
        raise OllamaUnavailableError("Local Ollama is unavailable.")

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        unavailable,
    )

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_uuid = uuid.UUID(business_id)
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 1},
        )

        assert response.status_code == 503

        with SessionLocal() as db:
            count = db.scalar(
                select(func.count())
                .select_from(SentimentAnalysis)
                .where(
                    SentimentAnalysis.business_id == business_uuid
                )
            )
            assert count == 0

    finally:
        cleanup([user_id], business_ids)


def test_invalid_model_output_returns_502_without_saving(monkeypatch):
    user_id, headers = create_user()
    business_ids = []

    def invalid_output(_review_text):
        raise OllamaOutputError("Evidence validation failed.")

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        invalid_output,
    )

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_uuid = uuid.UUID(business_id)
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 1},
        )

        assert response.status_code == 502

        with SessionLocal() as db:
            count = db.scalar(
                select(func.count())
                .select_from(SentimentAnalysis)
                .where(
                    SentimentAnalysis.business_id == business_uuid
                )
            )
            assert count == 0

    finally:
        cleanup([user_id], business_ids)


def test_aspect_summary_merges_price_variants_without_changing_raw_results(
    monkeypatch,
):
    user_id, headers = create_user()
    business_ids = []

    def fake_normalized_analyze(review_text):
        text = review_text.casefold()

        if "expensive" in text:
            return SentimentModelOutput(
                overall_sentiment="negative",
                confidence_level="high",
                aspects=[
                    {
                        "aspect": "price",
                        "sentiment": "negative",
                        "evidence": "expensive",
                    },
                    {
                        "aspect": "delivery",
                        "sentiment": "negative",
                        "evidence": "delivery was late",
                    },
                ],
                main_complaint="The product was expensive and delivery was late.",
                main_appreciation="",
                explanation="The review criticizes price and delivery.",
            )

        if "reasonable prices" in text:
            return SentimentModelOutput(
                overall_sentiment="positive",
                confidence_level="high",
                aspects=[
                    {
                        "aspect": "prices",
                        "sentiment": "positive",
                        "evidence": "reasonable prices",
                    },
                    {
                        "aspect": "shopping experience",
                        "sentiment": "positive",
                        "evidence": "Good shopping experience",
                    },
                ],
                main_complaint="",
                main_appreciation="Good shopping experience with reasonable prices.",
                explanation="The review praises shopping experience and prices.",
            )

        return SentimentModelOutput(
            overall_sentiment="positive",
            confidence_level="high",
            aspects=[
                {
                    "aspect": "product quality",
                    "sentiment": "positive",
                    "evidence": "Excellent product quality",
                },
                {
                    "aspect": "service",
                    "sentiment": "positive",
                    "evidence": "friendly service",
                },
            ],
            main_complaint="",
            main_appreciation="Excellent product quality and friendly service.",
            explanation="The review praises product quality and service.",
        )

    monkeypatch.setattr(
        sentiment_service,
        "analyze_review_text",
        fake_normalized_analyze,
    )

    try:
        business = create_business(headers)
        business_id = business["id"]
        business_uuid = uuid.UUID(business_id)
        business_ids.append(business_id)
        seed_feedback(business_id)

        response = client.post(
            analyze_url(business_id),
            headers=headers,
            params={"limit": 10},
        )

        assert response.status_code == 200
        assert response.json()["analyzed_count"] == 3

        summary_response = client.get(
            summary_url(business_id),
            headers=headers,
        )

        assert summary_response.status_code == 200
        summary = summary_response.json()

        price_rows = [
            item
            for item in summary["aspect_summary"]
            if item["aspect"].casefold() == "price"
        ]

        assert len(price_rows) == 1

        price = price_rows[0]
        assert price["mention_count"] == 2
        assert price["positive_count"] == 1
        assert price["negative_count"] == 1
        assert price["neutral_count"] == 0

        assert not any(
            item["aspect"].casefold() == "prices"
            for item in summary["aspect_summary"]
        )

        # Verify original saved AI labels remain untouched.
        with SessionLocal() as db:
            analyses = db.execute(
                select(SentimentAnalysis).where(
                    SentimentAnalysis.business_id == business_uuid
                )
            ).scalars().all()

            raw_aspects = {
                analysis.feedback_id: analysis.aspects
                for analysis in analyses
            }

            assert any(
                item["aspect"] == "price"
                for item in raw_aspects["SFB-002"]
            )

            assert any(
                item["aspect"] == "prices"
                for item in raw_aspects["SFB-003"]
            )

    finally:
        cleanup([user_id], business_ids)
