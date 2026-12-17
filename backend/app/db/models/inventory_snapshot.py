import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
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


class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "import_batch_id"],
            ["import_batches.business_id", "import_batches.id"],
            ondelete="CASCADE",
            name="fk_inventory_business_batch",
        ),
        ForeignKeyConstraint(
            ["business_id", "sku"],
            ["products.business_id", "products.sku"],
            name="fk_inventory_business_product_sku",
        ),
        UniqueConstraint(
            "import_batch_id",
            "source_row_number",
            name="uq_inventory_batch_source_row",
        ),
        UniqueConstraint(
            "business_id",
            "sku",
            "snapshot_date",
            name="uq_inventory_business_sku_date",
        ),
        CheckConstraint(
            "source_row_number >= 2",
            name="ck_inventory_source_row_number",
        ),
        CheckConstraint(
            "quantity_on_hand >= 0",
            name="ck_inventory_quantity_nonnegative",
        ),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_inventory_reorder_nonnegative",
        ),
        CheckConstraint(
            "unit_cost IS NULL OR unit_cost >= 0",
            name="ck_inventory_unit_cost_nonnegative",
        ),
        Index(
            "ix_inventory_business_snapshot_date",
            "business_id",
            "snapshot_date",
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

    snapshot_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    sku: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    quantity_on_hand: Mapped[Decimal] = mapped_column(
        Numeric(14, 3),
        nullable=False,
    )

    reorder_level: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 3),
        nullable=True,
    )

    unit_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
