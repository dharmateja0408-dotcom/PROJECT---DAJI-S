import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SalesCoverageDeclaration(Base):
    """Auditable declaration of complete business sales date coverage."""

    __tablename__ = "sales_coverage_declarations"

    __table_args__ = (
        CheckConstraint(
            "end_date >= start_date",
            name="ck_sales_coverage_valid_date_range",
        ),
        CheckConstraint(
            "(revoked_at IS NOT NULL) OR "
            "(revoked_by_user_id IS NULL AND revocation_reason IS NULL)",
            name="ck_sales_coverage_revocation_consistency",
        ),
        Index(
            "ix_sales_coverage_business_dates",
            "business_id",
            "start_date",
            "end_date",
        ),
        Index(
            "ix_sales_coverage_business_revoked",
            "business_id",
            "revoked_at",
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

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)

    business_timezone: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    declared_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    declared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    declaration_note: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    revocation_reason: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
