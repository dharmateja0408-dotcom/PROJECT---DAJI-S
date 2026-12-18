import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CustomerFeedback(Base):
    __tablename__ = "customer_feedback"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "import_batch_id"],
            ["import_batches.business_id", "import_batches.id"],
            ondelete="CASCADE",
            name="fk_feedback_business_batch",
        ),
        UniqueConstraint(
            "business_id",
            "feedback_id",
            name="uq_feedback_business_feedback_id",
        ),
        UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_feedback_batch_source_row",
        ),
        CheckConstraint(
            "source_row_number >= 2",
            name="ck_feedback_source_row_number",
        ),
        CheckConstraint(
            "rating BETWEEN 1 AND 5",
            name="ck_feedback_rating_range",
        ),
        CheckConstraint(
            "length(trim(feedback_id)) > 0",
            name="ck_feedback_id_nonempty",
        ),
        CheckConstraint(
            "length(trim(review_text)) > 0",
            name="ck_feedback_review_nonempty",
        ),
        Index(
            "ix_feedback_business_submitted_at",
            "business_id",
            "submitted_at",
        ),
        Index(
            "ix_feedback_business_rating",
            "business_id",
            "rating",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )

    import_batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )

    source_row_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    feedback_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    rating: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    review_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    channel: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
