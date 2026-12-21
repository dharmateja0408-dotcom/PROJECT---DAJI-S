import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IntelligenceRun(Base):
    """A real multi-intelligence collaboration run coordinated by the backend engine."""

    __tablename__ = "intelligence_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'running', 'completed', 'partial', 'failed')",
            name="ck_intel_runs_status",
        ),
        Index("ix_intel_runs_business_created", "business_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str] = mapped_column(String(80), nullable=False, default="general_analysis", server_default=text("'general_analysis'"))
    execution_plan_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planned", server_default=text("'planned'"))
    unified_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    structured_answer_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    conflicts_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    data_limitations_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    confidence_label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class IntelligenceTask(Base):
    """A concrete task executed by one of the 9 specialist intelligence modules."""

    __tablename__ = "intelligence_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed', 'skipped')",
            name="ck_intel_tasks_status",
        ),
        Index("ix_intel_tasks_run_specialist", "run_id", "specialist_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intelligence_runs.id", ondelete="CASCADE"), nullable=False
    )
    specialist_key: Mapped[str] = mapped_column(String(40), nullable=False)
    task_title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default=text("'pending'"))
    depends_on_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    inputs_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    outputs_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    evidence_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CollaborationEvent(Base):
    """Persisted live collaboration event emitted during real specialist task execution."""

    __tablename__ = "collaboration_events"
    __table_args__ = (
        Index("ix_collab_events_run_seq", "run_id", "sequence_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intelligence_runs.id", ondelete="CASCADE"), nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    specialist_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payload_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class VoiceSession(Base):
    """Multilingual push-to-talk voice interaction history (English, Telugu, Hindi)."""

    __tablename__ = "voice_sessions"
    __table_args__ = (
        CheckConstraint("language_code IN ('en', 'te', 'hi', 'auto')", name="ck_voice_sessions_lang"),
        CheckConstraint("status IN ('completed', 'fallback_text', 'error')", name="ck_voice_sessions_status"),
        Index("ix_voice_sessions_business_user_created", "business_id", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    language_code: Mapped[str] = mapped_column(String(8), nullable=False, default="en", server_default=text("'en'"))
    detected_language: Mapped[str | None] = mapped_column(String(12), nullable=True)
    transcript_text: Mapped[str] = mapped_column(Text, nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    stt_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="browser_web_speech", server_default=text("'browser_web_speech'"))
    tts_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="browser_speech_synthesis", server_default=text("'browser_speech_synthesis'"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="completed", server_default=text("'completed'"))
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
