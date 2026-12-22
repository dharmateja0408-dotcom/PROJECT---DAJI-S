"""Upgrades 4, 8 & 9 — Advisor 2.0, Live Multi-Intelligence Collaboration (SSE/WS), and Multilingual Voice API Routes."""

import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.core.tokens import decode_access_token
from app.core.config import settings
from app.api.deps import valid_access_session
from app.db.models import BusinessMembership, CollaborationEvent, User
from app.db.session import SessionLocal, get_db
from app.services.advisor_v2 import ask_advisor_v2
from app.services.collaboration_engine import (
    execute_collaboration_run,
    get_collaboration_run_detail,
    list_collaboration_runs,
)
from app.services.specialists import list_specialists
from app.services.voice_service import SUPPORTED_LANGUAGES, list_voice_sessions, process_voice_query

router = APIRouter(prefix="/api/v1/businesses", tags=["Advisor, Collaboration & Voice"])


class AdvisorQueryPayload(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    sku_hint: str | None = None


class CollaborationRunPayload(BaseModel):
    question: str = Field(min_length=2, max_length=2000)


class VoiceQueryPayload(BaseModel):
    transcript_text: str = Field(min_length=1, max_length=2000)
    language_code: str = Field(default="auto", pattern="^(en|te|hi|auto)$")
    stt_provider: str | None = None
    tts_provider: str | None = None
    duration_ms: int | None = Field(default=None, ge=0, le=600000)


@router.post("/{business_id}/advisor/ask")
def ask_advisor_endpoint(
    business_id: uuid.UUID,
    payload: AdvisorQueryPayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return ask_advisor_v2(
        db,
        business_id=business_id,
        user_id=current_user.id,
        question=payload.question,
        user_role=membership.role,
        sku_hint=payload.sku_hint,
    )


@router.get("/{business_id}/collaboration/specialists")
def read_specialists(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
):
    return {"specialists": list_specialists()}


@router.post("/{business_id}/collaboration/runs", status_code=status.HTTP_201_CREATED)
def create_collaboration_run(
    business_id: uuid.UUID,
    payload: CollaborationRunPayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    run = execute_collaboration_run(
        db,
        business_id=business_id,
        user_id=current_user.id,
        question=payload.question,
        user_role=membership.role,
    )
    return get_collaboration_run_detail(db, business_id=business_id, run_id=run.id)


@router.get("/{business_id}/collaboration/runs")
def read_collaboration_runs(
    business_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return {"runs": list_collaboration_runs(db, business_id=business_id, limit=limit)}


@router.get("/{business_id}/collaboration/runs/{run_id}")
def read_collaboration_run_detail(
    business_id: uuid.UUID,
    run_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    try:
        return get_collaboration_run_detail(db, business_id=business_id, run_id=run_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{business_id}/collaboration/runs/{run_id}/stream")
def stream_collaboration_events(
    business_id: uuid.UUID,
    run_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    """Stream real persisted collaboration events via Server-Sent Events (SSE)."""
    events = db.execute(
        select(CollaborationEvent)
        .where(
            CollaborationEvent.business_id == business_id,
            CollaborationEvent.run_id == run_id,
        )
        .order_by(asc(CollaborationEvent.sequence_number))
    ).scalars().all()

    def generate():
        for ev in events:
            data = json.dumps({
                "sequence_number": ev.sequence_number,
                "event_type": ev.event_type,
                "specialist_key": ev.specialist_key,
                "payload": ev.payload_json or {},
                "created_at": ev.created_at.isoformat(),
            })
            yield f"event: {ev.event_type}\ndata: {data}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.websocket("/{business_id}/collaboration/runs/{run_id}/ws")
async def collaboration_websocket(websocket: WebSocket, business_id: uuid.UUID, run_id: uuid.UUID):
    """Authenticated WebSocket stream delivering persisted real collaboration events."""
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.cors_origin_list:
        await websocket.close(code=1008, reason="Forbidden origin")
        return
    protocols = websocket.scope.get("subprotocols", [])
    auth_header = websocket.headers.get("authorization", "")
    raw_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
    if not raw_token and "dajis" in protocols:
        raw_token = next((p[7:] for p in protocols if p.startswith("bearer.")), None)

    if not raw_token:
        await websocket.close(code=1008, reason="Authentication required")
        return

    try:
        payload = decode_access_token(raw_token)
        if payload.get("type") != "access":
            await websocket.close(code=1008, reason="Invalid token type")
            return
        user_id = uuid.UUID(payload["sub"])
    except Exception:
        await websocket.close(code=1008, reason="Invalid or expired token")
        return

    with SessionLocal() as db:
        user = db.get(User, user_id)
        membership = db.execute(
            select(BusinessMembership).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.user_id == user_id,
                BusinessMembership.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if (user is None or not user.is_active or user.email_verified_at is None
                or membership is None or not valid_access_session(db, payload, user_id)):
            await websocket.close(code=1008, reason="Forbidden")
            return

    await websocket.accept(subprotocol="dajis" if "dajis" in protocols else None)
    try:
        with SessionLocal() as db:
            events = db.execute(
                select(CollaborationEvent)
                .where(
                    CollaborationEvent.business_id == business_id,
                    CollaborationEvent.run_id == run_id,
                )
                .order_by(asc(CollaborationEvent.sequence_number))
            ).scalars().all()
            for ev in events:
                await websocket.send_json({
                    "sequence_number": ev.sequence_number,
                    "event_type": ev.event_type,
                    "specialist_key": ev.specialist_key,
                    "payload": ev.payload_json or {},
                    "created_at": ev.created_at.isoformat(),
                })
        await websocket.send_json({"event_type": "stream_end"})
    except WebSocketDisconnect:
        return
    finally:
        await websocket.close()


@router.get("/{business_id}/voice/languages")
def read_voice_languages(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
):
    return {"languages": SUPPORTED_LANGUAGES}


@router.post("/{business_id}/voice/query", status_code=status.HTTP_201_CREATED)
def voice_query_endpoint(
    business_id: uuid.UUID,
    payload: VoiceQueryPayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    try:
        return process_voice_query(
            db,
            business_id=business_id,
            user_id=current_user.id,
            transcript_text=payload.transcript_text,
            language_code=payload.language_code,
            user_role=membership.role,
            stt_provider=payload.stt_provider,
            tts_provider=payload.tts_provider,
            duration_ms=payload.duration_ms,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{business_id}/voice/sessions")
def read_voice_sessions(
    business_id: uuid.UUID,
    current_user: CurrentUser,
    limit: int = Query(default=30, ge=1, le=100),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rows = list_voice_sessions(db, business_id=business_id, user_id=current_user.id, limit=limit)
    return {
        "sessions": [
            {
                "id": str(s.id),
                "language_code": s.language_code,
                "detected_language": s.detected_language,
                "transcript_text": s.transcript_text,
                "response_text": s.response_text,
                "stt_provider": s.stt_provider,
                "tts_provider": s.tts_provider,
                "status": s.status,
                "duration_ms": s.duration_ms,
                "metadata": s.metadata_json or {},
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]
    }
