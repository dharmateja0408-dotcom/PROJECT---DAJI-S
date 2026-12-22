import json
import time
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfoNotFoundError
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, valid_access_session
from app.core.tokens import decode_access_token
from app.api.permissions import require_business_roles
from app.db.models import (
    AssistantConversation,
    AssistantMessage,
    Business,
    BusinessMembership,
    User,
)
from app.db.session import SessionLocal, get_db
from app.schemas.assistant import (
    AssistantConversationCreate,
    AssistantConversationRead,
    AssistantMessageCreate,
    AssistantMessageRead,
)
from app.services.assistant_rate_limit import (
    AssistantRateLimitExceeded,
    consume_assistant_request,
)
from app.services.assistant import (
    AssistantOutputError,
    AssistantUnavailableError,
    generate_assistant_answer,
    stream_assistant_answer,
    build_deterministic_sales_summary,
    run_approved_analytics_tools,
)


router = APIRouter(prefix="/api/v1/businesses", tags=["DAJIS AI Assistant"])
READ_ROLES = ("owner", "manager", "analyst", "viewer")


def _owned_conversation(
    db: Session,
    *,
    business_id: uuid.UUID,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
) -> AssistantConversation:
    conversation = db.execute(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.business_id == business_id,
            AssistantConversation.user_id == user_id,
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


def _message_read(message: AssistantMessage) -> AssistantMessageRead:
    metadata = message.message_metadata or {}
    return AssistantMessageRead(
        id=message.id,
        role=message.role,
        content=message.content,
        created_at=message.created_at,
        sources=metadata.get("sources", []),
        model=metadata.get("model"),
        context_generated_at=metadata.get("context_generated_at"),
        data_quality_status=metadata.get("data_quality_status"),
    )


@router.get("/{business_id}/assistant/conversations", response_model=list[AssistantConversationRead])
def list_assistant_conversations(
    business_id: uuid.UUID,
    current_user: CurrentUser,
    limit: int = Query(default=30, ge=1, le=100),
    membership: BusinessMembership = Depends(require_business_roles(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(AssistantConversation)
        .where(
            AssistantConversation.business_id == business_id,
            AssistantConversation.user_id == current_user.id,
        )
        .order_by(AssistantConversation.updated_at.desc())
        .limit(limit)
    ).scalars().all()
    return rows


@router.post(
    "/{business_id}/assistant/conversations",
    response_model=AssistantConversationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_assistant_conversation(
    business_id: uuid.UUID,
    payload: AssistantConversationCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    conversation = AssistantConversation(
        business_id=business_id,
        user_id=current_user.id,
        title=(payload.title or "New conversation")[:120],
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get(
    "/{business_id}/assistant/conversations/{conversation_id}/messages",
    response_model=list[AssistantMessageRead],
)
def list_assistant_messages(
    business_id: uuid.UUID,
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    limit: int = Query(default=100, ge=1, le=200),
    membership: BusinessMembership = Depends(require_business_roles(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    _owned_conversation(
        db,
        business_id=business_id,
        conversation_id=conversation_id,
        user_id=current_user.id,
    )
    rows = db.execute(
        select(AssistantMessage)
        .where(AssistantMessage.conversation_id == conversation_id)
        .order_by(AssistantMessage.created_at.desc())
        .limit(limit)
    ).scalars().all()
    return [_message_read(item) for item in reversed(rows)]


@router.post(
    "/{business_id}/assistant/conversations/{conversation_id}/messages",
    response_model=AssistantMessageRead,
    status_code=status.HTTP_201_CREATED,
)
def send_assistant_message(
    business_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: AssistantMessageCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    conversation = _owned_conversation(
        db,
        business_id=business_id,
        conversation_id=conversation_id,
        user_id=current_user.id,
    )
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=404, detail="Business not found.")

    try:
        consume_assistant_request(db, current_user.id)
    except AssistantRateLimitExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="DAJIS AI request limit reached. Please try again shortly.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from None

    question = payload.content.strip()
    user_message = AssistantMessage(
        conversation_id=conversation_id,
        role="user",
        content=question,
    )
    db.add(user_message)
    conversation.updated_at = datetime.now(timezone.utc)
    if conversation.title == "New conversation":
        conversation.title = (question[:117] + "…") if len(question) > 120 else question
    db.commit()
    db.refresh(user_message)

    try:
        snapshot = run_approved_analytics_tools(db, business)
        history_rows = db.execute(
            select(AssistantMessage)
            .where(AssistantMessage.conversation_id == conversation_id)
            .order_by(AssistantMessage.created_at.desc())
            .limit(12)
        ).scalars().all()
        history = [
            {"role": row.role, "content": row.content}
            for row in reversed(history_rows)
        ]
        deterministic_sales_summary = build_deterministic_sales_summary(
            question_history=history,
            analytics_snapshot=snapshot,
        )

        if deterministic_sales_summary is None:
            output = generate_assistant_answer(
                question_history=history,
                analytics_snapshot=snapshot,
            )
            response_model_name = settings_model_name()
        else:
            output = deterministic_sales_summary
            response_model_name = "DAJIS verified analytics"
    except AssistantUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from None
    except AssistantOutputError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from None
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    business_context = snapshot["business_snapshot"]
    assistant_message = AssistantMessage(
        conversation_id=conversation_id,
        role="assistant",
        content=output.answer,
        message_metadata={
            "sources": output.sources,
            "model": response_model_name,
            "tools_used": snapshot["tools_used"],
            "context_generated_at": business_context["generated_at"],
            "data_quality_status": business_context["data_quality"]["overall_status"],
        },
    )
    db.add(assistant_message)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(assistant_message)
    return _message_read(assistant_message)


def settings_model_name() -> str:
    from app.core.config import settings
    return settings.OLLAMA_MODEL


class VoiceStreamRequest(AssistantMessageCreate):
    locale: Literal["en-IN", "te-IN", "hi-IN"] = "en-IN"


@router.post("/{business_id}/assistant/conversations/{conversation_id}/messages/stream")
def stream_assistant_message(
    business_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: VoiceStreamRequest,
    request: Request,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles(*READ_ROLES)),
    db: Session = Depends(get_db),
):
    """Authenticated NDJSON text stream for voice; no microphone audio is stored."""
    user_id = current_user.id
    access_token = request.headers["authorization"].split(" ", 1)[1]
    conversation = _owned_conversation(db, business_id=business_id,
                                         conversation_id=conversation_id, user_id=user_id)
    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(status_code=404, detail="Business not found.")
    try:
        consume_assistant_request(db, user_id)
    except AssistantRateLimitExceeded as exc:
        raise HTTPException(status_code=429, detail="DAJIS AI request limit reached.",
                            headers={"Retry-After": str(exc.retry_after)}) from None

    question = payload.content
    db.add(AssistantMessage(conversation_id=conversation_id, role="user", content=question))
    conversation.updated_at = datetime.now(timezone.utc)
    if conversation.title == "New conversation":
        conversation.title = question[:117] + "…" if len(question) > 120 else question
    db.commit()
    snapshot = run_approved_analytics_tools(db, business)
    rows = db.scalars(select(AssistantMessage).where(
        AssistantMessage.conversation_id == conversation_id
    ).order_by(AssistantMessage.created_at.desc(), AssistantMessage.id.desc()).limit(12)).all()
    history = [{"role": row.role, "content": row.content} for row in reversed(rows)]
    deterministic = build_deterministic_sales_summary(question_history=history, analytics_snapshot=snapshot)

    def authorize_stream():
        try:
            claims = decode_access_token(access_token)
            if claims.get("type") != "access" or uuid.UUID(claims["sub"]) != user_id:
                raise PermissionError()
        except Exception:
            raise PermissionError("Session ended.") from None
        with SessionLocal() as check_db:
            user = check_db.get(User, user_id)
            member = check_db.scalar(select(BusinessMembership.id).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.user_id == user_id,
                BusinessMembership.is_active.is_(True),
            ))
            if (not user or not user.is_active or user.email_verified_at is None
                    or member is None or not valid_access_session(check_db, claims, user_id)):
                raise PermissionError("Session ended.")

    def save_answer(output, model_name):
        authorize_stream()
        with SessionLocal() as save_db:
            active = save_db.scalar(select(BusinessMembership.id).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.user_id == user_id,
                BusinessMembership.is_active.is_(True),
            ))
            if active is None:
                raise PermissionError("Membership ended.")
            _owned_conversation(save_db, business_id=business_id,
                                conversation_id=conversation_id, user_id=user_id)
            context = snapshot["business_snapshot"]
            msg = AssistantMessage(conversation_id=conversation_id, role="assistant",
                content=output.answer, message_metadata={
                    "sources": output.sources, "model": model_name,
                    "tools_used": snapshot["tools_used"],
                    "context_generated_at": context["generated_at"],
                    "data_quality_status": context["data_quality"]["overall_status"],
                })
            save_db.add(msg)
            save_db.commit()
            save_db.refresh(msg)
            return str(msg.id)

    async def events():
        def line(event):
            return json.dumps(event, ensure_ascii=False) + "\n"
        try:
            await run_in_threadpool(authorize_stream)
            last_check = time.monotonic()
            output = None
            if deterministic is not None:
                output = deterministic
                yield line({"type": "delta", "text": output.answer})
            else:
                async for event in stream_assistant_answer(question_history=history, analytics_snapshot=snapshot, locale=payload.locale):
                    if time.monotonic() - last_check >= 5:
                        await run_in_threadpool(authorize_stream)
                        last_check = time.monotonic()
                    if event["type"] == "delta":
                        yield line(event)
                    else:
                        output = event["output"]
            if output is None:
                raise AssistantOutputError("Incomplete response.")
            model_name = "DAJIS verified analytics" if deterministic is not None else settings_model_name()
            message_id = await run_in_threadpool(save_answer, output, model_name)
            yield line({"type": "complete", "message_id": message_id, "text": output.answer})
        except (AssistantUnavailableError, AssistantOutputError, PermissionError):
            yield line({"type": "error", "message": "Voice response unavailable. Please retry."})
        except Exception:
            # Do not include provider errors, transcripts or credentials in stream/logs.
            yield line({"type": "error", "message": "Voice response could not be saved. Please retry."})

    return StreamingResponse(events(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
