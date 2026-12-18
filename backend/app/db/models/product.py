import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Product(Base):
    __tablename__ = "products"

    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "sku",
            name="uq_products_business_sku",
        ),
        UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_products_batch_source_row",
        ),
        ForeignKeyConstraint(
            ["business_id", "import_batch_id"],
            ["import_batches.business_id", "import_batches.id"],
            ondelete="CASCADE",
            name="fk_products_business_batch",
        ),
        CheckConstraint(
            "source_row_number >= 2",
            name="ck_products_source_row_number",
        ),
        CheckConstraint(
            "selling_price >= 0",
            name="ck_products_selling_price",
        ),
        CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0",
            name="ck_products_cost_price",
        ),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_products_reorder_level",
        ),
        CheckConstraint(
            "supplier_lead_time_days IS NULL OR "
            "supplier_lead_time_days BETWEEN 0 AND 3650",
            name="ck_products_supplier_lead_time_days",
        ),
        Index(
            "ix_products_business_category",
            "business_id",
            "category",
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

    sku: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    product_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    category: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    unit: Mapped[str] = mapped_column(
        String(30),
        default="each",
        server_default=text("'each'"),
        nullable=False,
    )

    selling_price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    cost_price: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
        nullable=True,
    )

    reorder_level: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 3),
        nullable=True,
    )

    supplier_lead_time_days: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
