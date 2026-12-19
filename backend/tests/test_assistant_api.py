import uuid

import pytest
from fastapi.testclient import TestClient

from app.db.models import AssistantConversation, AssistantMessage
from app.main import app
from app.services.assistant import AssistantModelOutput
from app.services.assistant import AssistantUnavailableError
from test_decision_context_api import decision_api_context
from app.api.routes import assistant as assistant_routes


client = TestClient(app)


def conversations_url(business_id):
    return f"/api/v1/businesses/{business_id}/assistant/conversations"


def messages_url(business_id, conversation_id):
    return f"{conversations_url(business_id)}/{conversation_id}/messages"


def create_conversation(business, headers):
    response = client.post(
        conversations_url(business["id"]),
        headers=headers,
        json={},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_conversations_are_private_to_their_creator(decision_api_context):
    business = decision_api_context["business"]
    members = decision_api_context["members"]
    conversation = create_conversation(business, members["owner"]["headers"])

    owner_list = client.get(
        conversations_url(business["id"]),
        headers=members["owner"]["headers"],
    )
    manager_list = client.get(
        conversations_url(business["id"]),
        headers=members["manager"]["headers"],
    )

    assert owner_list.status_code == 200, owner_list.text
    assert any(item["id"] == conversation["id"] for item in owner_list.json())
    assert manager_list.status_code == 200, manager_list.text
    assert manager_list.json() == []


def test_member_cannot_read_another_users_conversation(decision_api_context):
    business = decision_api_context["business"]
    members = decision_api_context["members"]
    conversation = create_conversation(business, members["owner"]["headers"])

    response = client.get(
        messages_url(business["id"], conversation["id"]),
        headers=members["manager"]["headers"],
    )
    assert response.status_code == 404


def test_non_member_and_unauthenticated_user_cannot_create_conversations(
    decision_api_context,
):
    business = decision_api_context["business"]
    outsider = decision_api_context["outsider"]

    denied = client.post(
        conversations_url(business["id"]),
        headers=outsider["headers"],
        json={},
    )
    unauthenticated = client.post(
        conversations_url(business["id"]),
        json={},
    )

    assert denied.status_code == 404
    assert unauthenticated.status_code == 401


def test_send_message_uses_approved_snapshot_and_persists_history(
    decision_api_context,
    monkeypatch,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    conversation = create_conversation(business, owner["headers"])
    calls = {}

    snapshot = {
        "business_snapshot": {
            "generated_at": "2026-12-19T08:00:00+00:00",
            "data_quality": {"overall_status": "partial"},
        },
        "validated_decisions": {"recommendations": []},
        "tools_used": [
            "get_business_intelligence_snapshot",
            "get_validated_decision_recommendations",
        ],
    }

    def fake_tools(db, received_business):
        calls["business_id"] = str(received_business.id)
        return snapshot

    def fake_answer(*, question_history, analytics_snapshot):
        calls["history"] = question_history
        calls["snapshot"] = analytics_snapshot
        return AssistantModelOutput(
            answer="Recorded sales are available, but overall data quality is partial.",
            sources=["sales", "decisions"],
        )

    monkeypatch.setattr(assistant_routes, "run_approved_analytics_tools", fake_tools)
    monkeypatch.setattr(assistant_routes, "generate_assistant_answer", fake_answer)

    question = "Summarise my business performance."
    response = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": question},
    )

    assert response.status_code == 201, response.text
    answer = response.json()
    assert answer["role"] == "assistant"
    assert answer["content"].startswith("Recorded sales")
    assert answer["sources"] == ["sales", "decisions"]
    assert answer["data_quality_status"] == "partial"
    assert calls["business_id"] == business["id"]
    assert calls["history"][-1] == {"role": "user", "content": question}
    assert calls["snapshot"] is snapshot
    assert snapshot["tools_used"] == [
        "get_business_intelligence_snapshot",
        "get_validated_decision_recommendations",
    ]

    history = client.get(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
    )
    assert history.status_code == 200, history.text
    rows = history.json()
    assert [row["role"] for row in rows] == ["user", "assistant"]
    assert rows[0]["content"] == question
    assert rows[1]["content"] == answer["content"]

    conversations = client.get(
        conversations_url(business["id"]),
        headers=owner["headers"],
    ).json()
    saved = next(item for item in conversations if item["id"] == conversation["id"])
    assert saved["title"] == question


def test_ollama_unavailable_returns_503_and_keeps_user_question(
    decision_api_context,
    monkeypatch,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    conversation = create_conversation(business, owner["headers"])

    monkeypatch.setattr(
        assistant_routes,
        "run_approved_analytics_tools",
        lambda db, received_business: {
            "business_snapshot": {
                "generated_at": "2026-12-19T08:00:00+00:00",
                "data_quality": {"overall_status": "limited"},
            },
            "validated_decisions": {"recommendations": []},
            "tools_used": [],
        },
    )

    def unavailable(**kwargs):
        raise AssistantUnavailableError("Test Ollama unavailable.")

    monkeypatch.setattr(assistant_routes, "generate_assistant_answer", unavailable)
    question = "What is my current sales position?"
    response = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": question},
    )
    assert response.status_code == 503

    history = client.get(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
    )
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["role"] == "user"
    assert history.json()[0]["content"] == question


@pytest.mark.parametrize("bad_content", ["", "   "])
def test_assistant_rejects_empty_messages(decision_api_context, bad_content):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    conversation = create_conversation(business, owner["headers"])
    response = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": bad_content},
    )
    assert response.status_code == 422

def _mock_assistant_success(monkeypatch, calls):
    snapshot = {
        "business_snapshot": {
            "generated_at": "2026-12-19T08:00:00+00:00",
            "data_quality": {"overall_status": "partial"},
        },
        "validated_decisions": {"recommendations": []},
        "tools_used": [],
    }

    def fake_tools(db, received_business):
        return snapshot

    def fake_answer(**kwargs):
        calls.append(kwargs)
        return AssistantModelOutput(answer="Test assistant response.", sources=[])

    monkeypatch.setattr(assistant_routes, "run_approved_analytics_tools", fake_tools)
    monkeypatch.setattr(assistant_routes, "generate_assistant_answer", fake_answer)


def test_assistant_minute_rate_limit_is_per_user_and_blocks_before_inference(
    decision_api_context,
    monkeypatch,
):
    from app.services import assistant_rate_limit

    monkeypatch.setattr(
        assistant_rate_limit.settings, "ASSISTANT_RATE_LIMIT_PER_MINUTE", 1
    )
    monkeypatch.setattr(
        assistant_rate_limit.settings, "ASSISTANT_RATE_LIMIT_PER_HOUR", 100
    )

    business = decision_api_context["business"]
    members = decision_api_context["members"]
    owner_conversation = create_conversation(business, members["owner"]["headers"])
    manager_conversation = create_conversation(business, members["manager"]["headers"])
    calls = []
    _mock_assistant_success(monkeypatch, calls)

    first = client.post(
        messages_url(business["id"], owner_conversation["id"]),
        headers=members["owner"]["headers"],
        json={"content": "First owner question"},
    )
    blocked = client.post(
        messages_url(business["id"], owner_conversation["id"]),
        headers=members["owner"]["headers"],
        json={"content": "Second owner question"},
    )
    manager_allowed = client.post(
        messages_url(business["id"], manager_conversation["id"]),
        headers=members["manager"]["headers"],
        json={"content": "Manager question"},
    )

    assert first.status_code == 201, first.text
    assert blocked.status_code == 429, blocked.text
    assert 1 <= int(blocked.headers["Retry-After"]) <= 60
    assert manager_allowed.status_code == 201, manager_allowed.text
    assert len(calls) == 2  # Rejected requests never trigger analytics / Ollama.

    owner_history = client.get(
        messages_url(business["id"], owner_conversation["id"]),
        headers=members["owner"]["headers"],
    )
    assert owner_history.status_code == 200
    assert [row["content"] for row in owner_history.json()] == [
        "First owner question",
        "Test assistant response.",
    ]


def test_assistant_hourly_rate_limit_returns_retry_after(
    decision_api_context,
    monkeypatch,
):
    from app.services import assistant_rate_limit

    monkeypatch.setattr(
        assistant_rate_limit.settings, "ASSISTANT_RATE_LIMIT_PER_MINUTE", 100
    )
    monkeypatch.setattr(
        assistant_rate_limit.settings, "ASSISTANT_RATE_LIMIT_PER_HOUR", 1
    )

    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    conversation = create_conversation(business, owner["headers"])
    calls = []
    _mock_assistant_success(monkeypatch, calls)

    first = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": "First hourly question"},
    )
    blocked = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": "Second hourly question"},
    )

    assert first.status_code == 201, first.text
    assert blocked.status_code == 429, blocked.text
    assert 1 <= int(blocked.headers["Retry-After"]) <= 3600
    assert len(calls) == 1




def _recorded_sales_test_snapshot():
    return {
        "business_snapshot": {
            "business_name": "DAJIS Test Grocery",
            "generated_at": "2026-12-20T01:00:00+05:30",
            "period": {
                "start_date": "2026-09-21",
                "end_date": "2026-12-19",
                "timezone": "Asia/Kolkata",
                "lookback_days": 90,
            },
            "sales": {
                "total_revenue": "439.00",
                "transaction_count": 3,
                "average_order_value": "146.33",
                "units_sold": "6.000",
                "daily_sales": [
                    {
                        "sale_date": "2026-12-17",
                        "revenue": "439.00",
                        "line_count": 3,
                    }
                ],
            },
            "data_quality": {
                "overall_status": "limited",
                "sales": {
                    "status": "partial",
                    "reasons": [
                        "The requested period has incomplete active sales coverage declarations."
                    ],
                },
            },
        },
        "validated_decisions": {"recommendations": []},
        "tools_used": ["get_business_intelligence_snapshot"],
    }


@pytest.mark.parametrize(
    "question",
    [
        "Summarize recorded sales for the last 7 days.",
        "Summarize recorded sales for March.",
        "Summarize recorded sales by product.",
        "Summarize recorded sales and recommend improvements.",
    ],
)
def test_extended_sales_requests_use_context_aware_assistant(
    decision_api_context,
    monkeypatch,
    question,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    conversation = create_conversation(business, owner["headers"])
    snapshot = _recorded_sales_test_snapshot()
    calls = []

    monkeypatch.setattr(
        assistant_routes,
        "run_approved_analytics_tools",
        lambda db, received_business: snapshot,
    )

    def fake_answer(*, question_history, analytics_snapshot):
        calls.append({
            "question_history": question_history,
            "analytics_snapshot": analytics_snapshot,
        })
        return AssistantModelOutput(
            answer="Context-aware assistant handled the extended request.",
            sources=["sales", "decisions"],
        )

    monkeypatch.setattr(
        assistant_routes,
        "generate_assistant_answer",
        fake_answer,
    )

    response = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": question},
    )

    assert response.status_code == 201, response.text
    answer = response.json()

    assert len(calls) == 1
    assert calls[0]["question_history"][-1] == {
        "role": "user",
        "content": question,
    }
    assert calls[0]["analytics_snapshot"] is snapshot
    assert answer["content"] == (
        "Context-aware assistant handled the extended request."
    )
    assert answer["sources"] == ["sales", "decisions"]
    assert answer["model"] == assistant_routes.settings_model_name()


def test_recorded_sales_summary_uses_verified_metrics_without_ollama(
    decision_api_context,
    monkeypatch,
):
    business = decision_api_context["business"]
    owner = decision_api_context["members"]["owner"]
    conversation = create_conversation(business, owner["headers"])

    snapshot = {
        "business_snapshot": {
            "business_name": "DAJIS Test Grocery",
            "generated_at": "2026-12-20T01:00:00+05:30",
            "period": {
                "start_date": "2026-09-21",
                "end_date": "2026-12-19",
                "timezone": "Asia/Kolkata",
                "lookback_days": 90,
            },
            "sales": {
                "total_revenue": "439.00",
                "transaction_count": 3,
                "average_order_value": "146.33",
                "units_sold": "6.000",
                "daily_sales": [
                    {
                        "sale_date": "2026-12-17",
                        "revenue": "439.00",
                        "line_count": 3,
                    }
                ],
            },
            "data_quality": {
                "overall_status": "limited",
                "sales": {
                    "status": "partial",
                    "reasons": [
                        "The requested period has incomplete active sales coverage declarations."
                    ],
                },
            },
        },
        "validated_decisions": {"recommendations": []},
        "tools_used": ["get_business_intelligence_snapshot"],
    }

    monkeypatch.setattr(
        assistant_routes,
        "run_approved_analytics_tools",
        lambda db, received_business: snapshot,
    )

    def ollama_must_not_be_called(**kwargs):
        raise AssertionError(
            "Ollama must not generate explicit recorded-sales totals."
        )

    monkeypatch.setattr(
        assistant_routes,
        "generate_assistant_answer",
        ollama_must_not_be_called,
    )

    question = (
        "Summarize recorded sales for DAJIS Test Grocery. "
        "Include net revenue, distinct transaction count, units sold, "
        "average order value, sales dates and data limitations."
    )

    response = client.post(
        messages_url(business["id"], conversation["id"]),
        headers=owner["headers"],
        json={"content": question},
    )

    assert response.status_code == 201, response.text
    answer = response.json()

    assert "₹439.00" in answer["content"]
    assert "Distinct transactions: 3." in answer["content"]
    assert "6.000" in answer["content"]
    assert "₹146.33" in answer["content"]
    assert "17 December 2026" in answer["content"]
    assert "incomplete active sales coverage declarations" in answer["content"]
    assert "zero-sales dates" in answer["content"]
    assert answer["sources"] == ["sales"]
    assert answer["model"] == "DAJIS verified analytics"
