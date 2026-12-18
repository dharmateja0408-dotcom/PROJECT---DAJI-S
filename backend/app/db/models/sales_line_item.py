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
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SalesLineItem(Base):
    __tablename__ = "sales_line_items"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "import_batch_id"],
            ["import_batches.business_id", "import_batches.id"],
            ondelete="CASCADE",
            name="fk_sales_business_batch",
        ),
        ForeignKeyConstraint(
            ["business_id", "sku"],
            ["products.business_id", "products.sku"],
            name="fk_sales_business_product_sku",
        ),
        UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_sales_batch_source_row",
        ),
        UniqueConstraint(
            "business_id",
            "transaction_id",
            "transaction_date",
            "sku",
            "quantity",
            "unit_price",
            "discount_amount",
            "tax_amount",
            "net_amount",
            name="uq_sales_business_exact_line",
        ),
        CheckConstraint(
            "source_row_number >= 2",
            name="ck_sales_source_row_number",
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_sales_quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_sales_unit_price_nonnegative",
        ),
        CheckConstraint(
            "discount_amount >= 0",
            name="ck_sales_discount_nonnegative",
        ),
        CheckConstraint(
            "tax_amount >= 0",
            name="ck_sales_tax_nonnegative",
        ),
        CheckConstraint(
            "net_amount >= 0",
            name="ck_sales_net_amount_nonnegative",
        ),
        Index(
            "ix_sales_business_transaction_date",
            "business_id",
            "transaction_date",
        ),
        Index(
            "ix_sales_business_sku_date",
            "business_id",
            "sku",
            "transaction_date",
        ),
        Index(
            "ix_sales_business_transaction_id",
            "business_id",
            "transaction_id",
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

    transaction_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    transaction_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    quantity: Mapped[Decimal] = mapped_column(
        Numeric(14, 3),
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0"),
        nullable=False,
    )

    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0"),
        nullable=False,
    )

    net_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
