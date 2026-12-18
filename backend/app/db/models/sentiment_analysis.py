import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SentimentAnalysis(Base):
    __tablename__ = "sentiment_analyses"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "feedback_id"],
            [
                "customer_feedback.business_id",
                "customer_feedback.feedback_id",
            ],
            ondelete="CASCADE",
            name="fk_sentiment_feedback_business",
        ),
        UniqueConstraint(
            "business_id",
            "feedback_id",
            name="uq_sentiment_business_feedback",
        ),
        CheckConstraint(
            "overall_sentiment IN "
            "('positive', 'neutral', 'negative', 'mixed')",
            name="ck_sentiment_overall_value",
        ),
        CheckConstraint(
            "confidence_level IN ('low', 'medium', 'high')",
            name="ck_sentiment_confidence_level",
        ),
        CheckConstraint(
            "explanation_source IN ('model', 'evidence_summary')",
            name="ck_sentiment_explanation_source",
        ),
        CheckConstraint(
            "length(review_sha256) = 64",
            name="ck_sentiment_review_hash_length",
        ),
        CheckConstraint(
            "length(trim(explanation)) > 0",
            name="ck_sentiment_explanation_nonempty",
        ),
        CheckConstraint(
            "jsonb_typeof(aspects) = 'array'",
            name="ck_sentiment_aspects_array",
        ),
        Index(
            "ix_sentiment_business_sentiment",
            "business_id",
            "overall_sentiment",
        ),
        Index(
            "ix_sentiment_business_analyzed_at",
            "business_id",
            "analyzed_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    feedback_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    review_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    model_name: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    prompt_version: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    overall_sentiment: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    confidence_level: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
    )

    aspects: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB,
        default=list,
        server_default=text("'[]'::jsonb"),
        nullable=False,
    )

    main_complaint: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    main_appreciation: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    explanation: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    explanation_source: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
    )

    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
