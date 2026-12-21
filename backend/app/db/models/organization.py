import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Store(Base):
    """A physical or online store branch belonging to a business (organization)."""

    __tablename__ = "stores"
    __table_args__ = (
        UniqueConstraint("business_id", "code", name="uq_stores_business_code"),
        UniqueConstraint("business_id", "id", name="uq_stores_business_id_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_stores_name_nonempty"),
        CheckConstraint("length(trim(code)) > 0", name="ck_stores_code_nonempty"),
        CheckConstraint(
            "store_type IN ('physical', 'warehouse', 'online', 'hybrid')",
            name="ck_stores_type",
        ),
        CheckConstraint(
            "length(country_code) = 2 AND country_code = upper(country_code)",
            name="ck_stores_country_code",
        ),
        Index("ix_stores_business_active", "business_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    store_type: Mapped[str] = mapped_column(String(20), nullable=False, default="physical", server_default=text("'physical'"))
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN", server_default=text("'IN'"))
    timezone: Mapped[str] = mapped_column(String(80), nullable=False, default="Asia/Kolkata", server_default=text("'Asia/Kolkata'"))
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    settings_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class StoreInventorySnapshot(Base):
    """Store-level inventory state including reserved, incoming, batch/lot, and expiry."""

    __tablename__ = "store_inventory_snapshots"
    __table_args__ = (
        CheckConstraint("quantity_on_hand >= 0", name="ck_store_inv_qty_nonneg"),
        CheckConstraint("reserved_quantity >= 0", name="ck_store_inv_reserved_nonneg"),
        CheckConstraint("incoming_quantity >= 0", name="ck_store_inv_incoming_nonneg"),
        CheckConstraint("wastage_quantity >= 0", name="ck_store_inv_wastage_nonneg"),
        CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_store_inv_cost_nonneg"),
        Index("ix_store_inv_business_store_date", "business_id", "store_id", "snapshot_date"),
        Index("ix_store_inv_business_sku_expiry", "business_id", "sku", "expiry_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False
    )
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_on_hand: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    reserved_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"), server_default=text("0"))
    incoming_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"), server_default=text("0"))
    wastage_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"), server_default=text("0"))
    reorder_level: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    batch_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    lot_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="manual", server_default=text("'manual'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuditLog(Base):
    """Immutable audit log capturing security and operational actions."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_business_created", "business_id", "created_at"),
        Index("ix_audit_logs_action", "action"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
