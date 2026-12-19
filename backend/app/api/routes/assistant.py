import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import (
    AssistantConversation,
    AssistantMessage,
    Business,
    BusinessMembership,
)
from app.db.session import get_db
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
