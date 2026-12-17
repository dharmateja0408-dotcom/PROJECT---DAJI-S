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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ImportIssue(Base):
    __tablename__ = "import_issues"

    __table_args__ = (
        CheckConstraint(
            "row_number IS NULL OR row_number >= 1",
            name="ck_import_issues_row_number",
        ),
        CheckConstraint(
            "severity IN ('error', 'warning')",
            name="ck_import_issues_severity",
        ),
        Index(
            "ix_import_issues_batch_row",
            "batch_id",
            "row_number",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("import_batches.id", ondelete="CASCADE"),
        nullable=False,
    )

    row_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    column_name: Mapped[str | None] = mapped_column(
        String(128),
        nullable=True,
    )

    severity: Mapped[str] = mapped_column(
        String(10),
        default="error",
        server_default=text("'error'"),
        nullable=False,
    )

    issue_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
