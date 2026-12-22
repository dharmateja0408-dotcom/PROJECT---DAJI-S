import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.api.routes import decision_tracking as tracking_routes
from app.db.models import Business
from app.db.session import SessionLocal
from app.main import app

from test_decision_context_api import decision_api_context


client = TestClient(app)
TEST_RECOMMENDATION_ID = "INV-001:tracking-integration-test"


def install_current_recommendation(monkeypatch, business_id=None):
    def fake_current(db, business, recommendation_id, **kwargs):
        if recommendation_id != TEST_RECOMMENDATION_ID or (business_id and str(business.id) != business_id):
            return None

        return {
            "recommendation_id": TEST_RECOMMENDATION_ID,
            "rule_id": "INV-001",
            "category": "inventory",
            "priority": "high",
            "title": "Verify test inventory stock",
            "summary": "Test recommendation evidence.",
            "recommended_action": "Verify the recorded stock.",
            "evidence": [{
                "source": "inventory", "metric": "quantity_on_hand",
                "observed_value": "0", "scope": "current_snapshot",
                "observed_on": "2026-12-19", "note": None,
            }],
            "affected_products": [],
            "limitations": [],
        }

    monkeypatch.setattr(
        tracking_routes,
        "_current_recommendation",
        fake_current,
    )


def status_url(business_id):
    return (
        f"/api/v1/businesses/{business_id}/decisions/"
        f"recommendations/{TEST_RECOMMENDATION_ID}/status"
    )


def history_url(business_id):
    return (
        f"/api/v1/businesses/{business_id}/decisions/"
        f"recommendations/{TEST_RECOMMENDATION_ID}/history"
    )


def update_status(business_id, headers, new_status, note=None):
    payload = {"status": new_status}
    if note is not None:
        payload["note"] = note

    return client.post(
        status_url(business_id),
        headers=headers,
        json=payload,
    )


def test_pending_recommendation_history_is_empty_and_unknown_remains_hidden(decision_api_context, monkeypatch):
    install_current_recommendation(monkeypatch)
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    response = client.get(history_url(business["id"]), headers=owner["headers"])
    assert response.status_code == 200
    assert response.json()["current_status"] == "pending"
    assert response.json()["events"] == []
    unknown = client.get(history_url(business["id"]).replace(TEST_RECOMMENDATION_ID, "unknown"), headers=owner["headers"])
    assert unknown.status_code == 404


def test_accept_complete_and_audit_history(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch)

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    accepted = update_status(
        business["id"],
        owner["headers"],
        "accepted",
        "We will review this today.",
    )

    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["note"] == "We will review this today."

    completed = update_status(
        business["id"],
        owner["headers"],
        "completed",
        "Physical stock verified and replenished.",
    )

    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"

    history = client.get(
        history_url(business["id"]),
        headers=owner["headers"],
    )

    assert history.status_code == 200, history.text
    data = history.json()

    assert data["current_status"] == "completed"
    assert len(data["events"]) == 2

    assert data["events"][0]["from_status"] is None
    assert data["events"][0]["to_status"] == "accepted"
    assert data["events"][0]["actor_user_id"] == owner["id"]

    assert data["events"][1]["from_status"] == "accepted"
    assert data["events"][1]["to_status"] == "completed"
    assert data["events"][1]["note"] == (
        "Physical stock verified and replenished."
    )


def test_completed_recommendation_cannot_be_reopened(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch)

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    assert update_status(
        business["id"], owner["headers"], "accepted"
    ).status_code == 200

    assert update_status(
        business["id"], owner["headers"], "completed"
    ).status_code == 200

    reopened = update_status(
        business["id"], owner["headers"], "accepted"
    )

    assert reopened.status_code == 409


def test_dismissed_recommendation_can_be_reopened(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch)

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    dismissed = update_status(
        business["id"], owner["headers"], "dismissed"
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "dismissed"

    reopened = update_status(
        business["id"], owner["headers"], "accepted"
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "accepted"

    history = client.get(
        history_url(business["id"]),
        headers=owner["headers"],
    ).json()

    assert history["current_status"] == "accepted"
    assert len(history["events"]) == 2
    assert history["events"][1]["from_status"] == "dismissed"
    assert history["events"][1]["to_status"] == "accepted"


def test_repeating_same_status_does_not_create_duplicate_event(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch)

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    first = update_status(
        business["id"], owner["headers"], "accepted"
    )
    second = update_status(
        business["id"], owner["headers"], "accepted"
    )

    assert first.status_code == 200
    assert second.status_code == 200

    history = client.get(
        history_url(business["id"]),
        headers=owner["headers"],
    ).json()

    assert len(history["events"]) == 1


def test_viewer_can_read_history_but_cannot_change_status(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch)

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    viewer = decision_api_context["members"]["viewer"]

    accepted = update_status(
        business["id"], owner["headers"], "accepted"
    )
    assert accepted.status_code == 200

    history = client.get(
        history_url(business["id"]),
        headers=viewer["headers"],
    )
    assert history.status_code == 200

    denied = update_status(
        business["id"], viewer["headers"], "completed"
    )
    assert denied.status_code == 403


def test_non_member_cannot_change_recommendation_status(
    decision_api_context,
):
    business = decision_api_context["business"]
    outsider = decision_api_context["outsider"]

    response = update_status(
        business["id"],
        outsider["headers"],
        "accepted",
    )

    assert response.status_code == 404


def test_arbitrary_recommendation_id_cannot_be_tracked(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch)

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    response = client.post(
        f"/api/v1/businesses/{business['id']}/decisions/"
        "recommendations/INV-FAKE:not-generated/status",
        headers=owner["headers"],
        json={"status": "accepted"},
    )

    assert response.status_code == 404


def test_status_validation_rejects_invalid_values(
    decision_api_context,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]

    response = client.post(
        status_url(business["id"]),
        headers=owner["headers"],
        json={"status": "pending"},
    )

    assert response.status_code == 422


def test_tracking_isolated_between_businesses(
    decision_api_context,
    monkeypatch,
):
    install_current_recommendation(monkeypatch, decision_api_context["business"]["id"])

    owner = decision_api_context["members"]["owner"]
    first_business = decision_api_context["business"]

    second_response = client.post(
        "/api/v1/businesses/",
        headers=owner["headers"],
        json={
            "name": f"Second Decision Store {uuid.uuid4().hex[:8]}",
            "business_type": "supermarket",
            "timezone": "Asia/Kolkata",
        },
    )
    assert second_response.status_code == 201, second_response.text
    second_business = second_response.json()

    try:
        created = update_status(
            first_business["id"],
            owner["headers"],
            "accepted",
        )
        assert created.status_code == 200

        isolated = client.get(
            history_url(second_business["id"]),
            headers=owner["headers"],
        )

        assert isolated.status_code == 404

    finally:
        with SessionLocal() as db:
            db.execute(
                delete(Business).where(
                    Business.id == uuid.UUID(second_business["id"])
                )
            )
            db.commit()


def test_unauthenticated_status_update_is_rejected(
    decision_api_context,
):
    business = decision_api_context["business"]

    response = client.post(
        status_url(business["id"]),
        json={"status": "accepted"},
    )

    assert response.status_code == 401



def test_accepted_recommendation_can_be_completed_after_rule_disappears(
    decision_api_context, monkeypatch,
):
    install_current_recommendation(monkeypatch)
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    accepted = update_status(business["id"], owner["headers"], "accepted")
    assert accepted.status_code == 200, accepted.text

    monkeypatch.setattr(tracking_routes, "_current_recommendation", lambda *args, **kwargs: None)
    completed = update_status(
        business["id"], owner["headers"], "completed",
        "The issue was resolved and verified.",
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
    history = client.get(history_url(business["id"]), headers=owner["headers"]).json()
    assert [event["to_status"] for event in history["events"]] == ["accepted", "completed"]
