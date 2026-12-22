import uuid
import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.db.models import AuthEmailToken, Business, BusinessAlert, User
from app.db.session import SessionLocal
from app.main import app
from app.services.alerts_engine import notification_matches
from app.services.auth_email import issue_email_token, token_hash
from app.services.briefing_service import generate_owner_briefing
from conftest import register_verified


def test_briefing_downgrade_refuses_long_values(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "alembic/versions/b8d1f3e5a7c9_widen_briefing_generated_by.py"
    spec = importlib.util.spec_from_file_location("briefing_width_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    operations = MagicMock()
    operations.get_bind.return_value.execute.return_value.first.return_value = (1,)
    monkeypatch.setattr(migration, "op", operations)
    with pytest.raises(RuntimeError, match="longer than 40"):
        migration.downgrade()
    operations.alter_column.assert_not_called()
    operations.get_bind.return_value.execute.return_value.first.return_value = None
    migration.downgrade()
    operations.alter_column.assert_called_once()


def test_email_token_is_committed_before_delivery_and_invalidated_on_failure(monkeypatch):
    email = f"transaction-{uuid.uuid4().hex}@example.com"
    with SessionLocal() as db:
        user = User(email=email, full_name="Transaction Test", password_hash="test")
        db.add(user)
        db.commit()
        user_id = user.id
        try:
            def delivery(address, purpose, raw):
                with SessionLocal() as other:
                    record = other.scalar(select(AuthEmailToken).where(AuthEmailToken.user_id == user_id))
                    assert record.token_hash == token_hash(raw)
                return False

            monkeypatch.setattr("app.services.auth_email.send_auth_email", delivery)
            with pytest.raises(HTTPException) as exc:
                issue_email_token(db, user, "reset")
            assert exc.value.status_code == 503
            assert db.scalar(select(AuthEmailToken).where(AuthEmailToken.user_id == user_id)) is None
        finally:
            db.execute(delete(User).where(User.id == user_id))
            db.commit()


def test_commit_failure_does_not_send_email(monkeypatch):
    email = f"commit-{uuid.uuid4().hex}@example.com"
    with SessionLocal() as db:
        user = User(email=email, full_name="Commit Test", password_hash="test")
        db.add(user)
        db.commit()
        user_id = user.id
        monkeypatch.setattr("app.services.auth_email.send_auth_email", lambda *a: pytest.fail("sent before commit"))
        try:
            with monkeypatch.context() as patch:
                patch.setattr(db, "commit", lambda: (_ for _ in ()).throw(RuntimeError("commit failed")))
                with pytest.raises(RuntimeError, match="commit failed"):
                    issue_email_token(db, user, "reset")
        finally:
            db.execute(delete(User).where(User.id == user_id))
            db.commit()


def test_notification_preferences_filter_actual_severity_and_category():
    pref = SimpleNamespace(min_severity="high", muted_categories_json=["stockout"])
    assert not notification_matches(pref, "medium", "sales")
    assert not notification_matches(pref, "critical", "stockout")
    assert notification_matches(pref, "high", "sales")
    assert notification_matches(pref, "critical", "sales")


def test_briefing_counts_all_new_open_alerts():
    with SessionLocal() as db:
        business = Business(name=f"Briefing {uuid.uuid4().hex}", business_type="retail", timezone="Asia/Kolkata")
        db.add(business)
        db.commit()
        bid = business.id
        try:
            first = generate_owner_briefing(db, business_id=bid)
            assert first.since_last_visit_json["new_alerts_since"] is None
            for i in range(12):
                db.add(BusinessAlert(business_id=bid, rule_key="test", dedupe_key=f"test:{i}",
                                     category="test", severity="low", title="Test", summary="Test",
                                     status="open" if i % 2 else "acknowledged", detected_at=datetime.now(UTC)))
            db.commit()
            briefing = generate_owner_briefing(db, business_id=bid)
            assert briefing.since_last_visit_json["new_alerts_since"] == 12
        finally:
            db.execute(delete(Business).where(Business.id == bid))
            db.commit()


def test_rate_limited_responses_keep_cors_and_security_headers():
    from app.core.config import settings
    from app.main import reset_rate_limits

    origin = settings.cors_origin_list[0]
    reset_rate_limits()
    try:
        client = TestClient(app)
        for _ in range(15):
            client.post("/api/v1/auth/forgot-password", json={"email": "missing@example.com"},
                        headers={"Origin": origin})
        response = client.post("/api/v1/auth/forgot-password", json={"email": "missing@example.com"},
                               headers={"Origin": origin})
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
        assert response.headers["x-content-type-options"] == "nosniff"
        response = client.post("/api/v1/auth/login", json={"email": "missing@example.com", "password": "wrong"},
                               headers={"Origin": origin})
        assert response.status_code == 429
        assert response.headers["access-control-allow-origin"] == origin
        assert response.headers["x-frame-options"] == "DENY"
    finally:
        reset_rate_limits()


def test_websocket_rejects_query_tokens_and_accepts_authenticated_protocol():
    from starlette.websockets import WebSocketDisconnect

    email = f"ws-{uuid.uuid4().hex}@example.com"
    client = TestClient(app)
    response = register_verified(client, "/api/v1/auth/register", json={
        "email": email, "full_name": "Socket Test", "password": "SecurePassword123!",
    })
    assert response.status_code == 201
    uid = uuid.UUID(response.json()["id"])
    bid = None
    try:
        login = client.post("/api/v1/auth/login", json={"email": email, "password": "SecurePassword123!"})
        token = login.json()["access_token"]
        business = client.post("/api/v1/businesses/", json={
            "name": "Socket Test", "business_type": "supermarket", "timezone": "Asia/Kolkata",
        }, headers={"Authorization": f"Bearer {token}"})
        assert business.status_code == 201, business.text
        bid = uuid.UUID(business.json()["id"])
        path = f"/api/v1/businesses/{bid}/collaboration/runs/{uuid.uuid4()}/ws"
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"{path}?token={token}"):
                pass
        with client.websocket_connect(path, subprotocols=["dajis", f"bearer.{token}"]) as socket:
            assert socket.accepted_subprotocol == "dajis"
            assert socket.receive_json()["event_type"] == "stream_end"
    finally:
        with SessionLocal() as db:
            if bid:
                db.execute(delete(Business).where(Business.id == bid))
            db.execute(delete(User).where(User.id == uid))
            db.commit()
