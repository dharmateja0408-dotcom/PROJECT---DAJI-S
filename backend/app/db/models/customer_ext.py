import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CustomerRecord(Base):
    """Privacy-preserving customer profile for RFM, cohort, churn, and CLV analytics."""

    __tablename__ = "customer_records"
    __table_args__ = (
        UniqueConstraint("business_id", "external_customer_id", name="uq_customer_business_ext_id"),
        Index("ix_customer_records_business_last_seen", "business_id", "last_seen_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    external_customer_id: Mapped[str] = mapped_column(String(120), nullable=False)
    display_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email_masked: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone_masked: Mapped[str | None] = mapped_column(String(40), nullable=True)
    consent_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown", server_default=text("'unknown'"))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CustomerTransaction(Base):
    """Customer-linked transaction summary used for retention, cohort, and CLV modeling."""

    __tablename__ = "customer_transactions"
    __table_args__ = (
        UniqueConstraint("business_id", "transaction_id", name="uq_customer_tx_business_txid"),
        CheckConstraint("net_amount >= 0", name="ck_customer_tx_net_nonneg"),
        CheckConstraint("item_count >= 0", name="ck_customer_tx_items_nonneg"),
        Index("ix_customer_tx_business_customer_date", "business_id", "customer_id", "transaction_date"),
        Index("ix_customer_tx_business_date", "business_id", "transaction_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_records.id", ondelete="CASCADE"), nullable=False
    )
    transaction_id: Mapped[str] = mapped_column(String(120), nullable=False)
    transaction_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    gross_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"), server_default=text("0"))
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    is_return: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    channel: Mapped[str] = mapped_column(String(30), nullable=False, default="in_store", server_default=text("'in_store'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
