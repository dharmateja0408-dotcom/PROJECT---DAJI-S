import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PricingHistory(Base):
    """Historical record of product selling price changes (manual, imported, or synced)."""

    __tablename__ = "pricing_history"
    __table_args__ = (
        CheckConstraint("new_price >= 0", name="ck_pricing_hist_new_nonneg"),
        Index("ix_pricing_hist_business_sku_from", "business_id", "sku", "effective_from"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    new_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    discount_percent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False, default="manual", server_default=text("'manual'"))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PricingScenario(Base):
    """Saved what-if pricing scenario requiring explicit owner approval before action."""

    __tablename__ = "pricing_scenarios"
    __table_args__ = (
        CheckConstraint("current_price >= 0 AND proposed_price >= 0", name="ck_pricing_scen_nonneg"),
        CheckConstraint(
            "status IN ('draft', 'reviewed', 'approved', 'rejected', 'archived')",
            name="ck_pricing_scen_status",
        ),
        Index("ix_pricing_scen_business_sku", "business_id", "sku"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    current_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    proposed_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    assumed_elasticity: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    elasticity_source: Mapped[str] = mapped_column(String(40), nullable=False, default="user_assumption", server_default=text("'user_assumption'"))
    baseline_daily_units: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    estimated_demand_delta_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    estimated_revenue_delta: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    estimated_profit_delta: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    assumptions_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_owner_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft", server_default=text("'draft'"))
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
