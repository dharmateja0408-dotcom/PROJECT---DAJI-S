import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProductAvailability(Base):
    """
    Daily SKU-level availability evidence.

    observed_minutes describes the period actually monitored.
    available_minutes is the subset of that monitored period in which
    customers could purchase the product.

    observation_complete is an explicit source assertion that the
    normal business trading window was fully observed.
    """

    __tablename__ = "product_availability"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "import_batch_id"],
            ["import_batches.business_id", "import_batches.id"],
            ondelete="CASCADE",
            name="fk_product_availability_business_batch",
        ),
        ForeignKeyConstraint(
            ["business_id", "sku"],
            ["products.business_id", "products.sku"],
            name="fk_product_availability_business_product_sku",
        ),
        UniqueConstraint(
            "business_id",
            "sku",
            "availability_date",
            name="uq_product_availability_business_sku_date",
        ),
        UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_product_availability_batch_source_row",
        ),
        CheckConstraint(
            "source_row_number >= 2",
            name="ck_product_availability_source_row_number",
        ),
        CheckConstraint(
            "observed_minutes BETWEEN 1 AND 1440",
            name="ck_product_availability_observed_minutes",
        ),
        CheckConstraint(
            "available_minutes >= 0 "
            "AND available_minutes <= observed_minutes",
            name="ck_product_availability_available_minutes",
        ),
        Index(
            "ix_product_availability_business_date",
            "business_id",
            "availability_date",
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

    availability_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    observed_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    available_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    observation_complete: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
    )

    source_note: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
