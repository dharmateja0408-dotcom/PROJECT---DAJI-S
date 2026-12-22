import asyncio
import json
from uuid import UUID

import httpx
from fastapi.testclient import TestClient

from app.api.routes import assistant as routes
from app.db.models import VoiceSession
from app.db.session import SessionLocal
from app.main import app
from app.services import assistant as service
from test_decision_context_api import decision_api_context

client = TestClient(app)


def test_stream_prefix_handles_partial_escapes_and_unicode():
    assert service._stream_answer_prefix('{"answer":"Hello\\nwor') == "Hello\nwor"
    assert service._stream_answer_prefix('{"answer":"A\\uD83D') == "A"
    assert service._stream_answer_prefix('{"answer":"A\\uD83D\\uDE00') == "A😀"
    assert service._stream_answer_prefix('{"answer":"A\\"B"') == 'A"B'


def test_local_model_stream_validates_final_output(monkeypatch):
    events = [
        {"message": {"content": '{"answer":"Sales '}},
        {"message": {"content": 'grew.","sources":["sales"]}'}, "done": True},
    ]
    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, content="\n".join(json.dumps(e) for e in events) + "\n"))
    original = httpx.AsyncClient
    monkeypatch.setattr(service.httpx, "AsyncClient", lambda **kw: original(transport=transport, **kw))

    async def collect():
        return [event async for event in service.stream_assistant_answer(
            question_history=[{"role": "user", "content": "Sales?"}], analytics_snapshot={})]

    result = asyncio.run(collect())
    assert "".join(e["text"] for e in result if e["type"] == "delta") == "Sales grew."
    assert result[-1]["output"].sources == ["sales"]


def test_voice_stream_auth_ownership_context_and_failure(decision_api_context, monkeypatch):
    business = decision_api_context["business"]["id"]
    members = decision_api_context["members"]
    owner = members["owner"]["headers"]
    base = f"/api/v1/businesses/{business}/assistant/conversations"
    conversation = client.post(base, headers=owner, json={}).json()["id"]
    url = f"{base}/{conversation}/messages/stream"
    assert client.post(url, json={"content": "Hello"}).status_code == 401
    assert client.post(url, headers=members["manager"]["headers"], json={"content": "Hello"}).status_code == 404
    assert client.post(url, headers=decision_api_context["outsider"]["headers"],
                       json={"content": "Hello"}).status_code == 404
    snapshot = {"business_snapshot": {"generated_at": "2026-12-22T00:00:00Z",
                "data_quality": {"overall_status": "limited"}}, "tools_used": []}
    monkeypatch.setattr(routes, "run_approved_analytics_tools", lambda *a: snapshot)
    monkeypatch.setattr(routes, "build_deterministic_sales_summary", lambda **kw: None)
    histories = []

    async def stream(**kw):
        histories.append(kw["question_history"])
        yield {"type": "delta", "text": "Hello "}
        yield {"type": "delta", "text": "again."}
        yield {"type": "complete", "output": service.AssistantModelOutput(answer="Hello again.", sources=[])}

    monkeypatch.setattr(routes, "stream_assistant_answer", stream)
    for question in ("First question", "Follow up"):
        response = client.post(url, headers=owner, json={"content": question})
        assert response.status_code == 200
        events = [json.loads(line) for line in response.text.splitlines()]
        assert [e["type"] for e in events] == ["delta", "delta", "complete"]
    assert {"role": "assistant", "content": "Hello again."} in histories[1]

    async def failed(**kw):
        yield {"type": "delta", "text": "Partial"}
        raise service.AssistantUnavailableError("offline")

    monkeypatch.setattr(routes, "stream_assistant_answer", failed)
    response = client.post(url, headers=owner, json={"content": "Failure"})
    assert [json.loads(line)["type"] for line in response.text.splitlines()] == ["delta", "error"]
    messages = client.get(f"{base}/{conversation}/messages", headers=owner).json()
    assert sum(m["role"] == "assistant" for m in messages) == 2

    monkeypatch.setattr(routes, "valid_access_session", lambda *args: False)
    response = client.post(url, headers=owner, json={"content": "Revoked"})
    assert [json.loads(line)["type"] for line in response.text.splitlines()] == ["error"]


def test_legacy_voice_history_is_private(decision_api_context):
    business = decision_api_context["business"]["id"]
    members = decision_api_context["members"]
    with SessionLocal() as db:
        from app.db.models import User
        from sqlalchemy import select
        owner = db.scalar(select(User).where(User.email == members["owner"]["email"]))
        db.add(VoiceSession(business_id=UUID(business), user_id=owner.id,
                            transcript_text="Private question", response_text="Private answer"))
        db.commit()
    url = f"/api/v1/businesses/{business}/voice/sessions"
    assert any(s["transcript_text"] == "Private question" for s in client.get(url, headers=members["owner"]["headers"]).json()["sessions"])
    assert client.get(url, headers=members["manager"]["headers"]).json()["sessions"] == []
