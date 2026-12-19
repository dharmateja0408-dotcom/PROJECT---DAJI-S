import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DecisionRecommendationState(Base):
    __tablename__ = "decision_recommendation_states"

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "recommendation_id",
            name="uq_decision_state_business_recommendation",
        ),
        CheckConstraint(
            "status IN ('accepted', 'dismissed', 'completed')",
            name="ck_decision_state_status",
        ),
        Index(
            "ix_decision_states_business_status",
            "business_id",
            "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    recommendation_id: Mapped[str] = mapped_column(
        String(180), nullable=False
    )
    rule_id: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    recommendation_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class DecisionRecommendationEvent(Base):
    __tablename__ = "decision_recommendation_events"

    __table_args__ = (
        CheckConstraint(
            "to_status IN ('accepted', 'dismissed', 'completed')",
            name="ck_decision_event_to_status",
        ),
        CheckConstraint(
            "from_status IS NULL OR from_status IN "
            "('accepted', 'dismissed', 'completed')",
            name="ck_decision_event_from_status",
        ),
        Index(
            "ix_decision_events_business_recommendation",
            "business_id",
            "recommendation_id",
        ),
        Index(
            "ix_decision_events_state_created",
            "state_id",
            "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    state_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("decision_recommendation_states.id", ondelete="CASCADE"),
        nullable=False,
    )
    recommendation_id: Mapped[str] = mapped_column(
        String(180), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
