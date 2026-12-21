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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CompetitorCandidate(Base):
    """Candidate competitor in the DISCOVER -> VERIFY -> APPROVE -> TRACK -> ANALYSE pipeline."""

    __tablename__ = "competitor_candidates"
    __table_args__ = (
        UniqueConstraint("business_id", "dedupe_fingerprint", name="uq_comp_cand_business_fp"),
        CheckConstraint("length(trim(name)) > 0", name="ck_comp_cand_name_nonempty"),
        CheckConstraint(
            "discovery_channel IN ('nearby_physical', 'online_retailer', 'marketplace', 'local_chain', 'manual', 'public_api')",
            name="ck_comp_cand_channel",
        ),
        CheckConstraint(
            "verification_status IN ('discovered', 'verified', 'approved', 'rejected', 'paused')",
            name="ck_comp_cand_status",
        ),
        CheckConstraint(
            "confidence_label IN ('high', 'medium', 'low')",
            name="ck_comp_cand_conf_label",
        ),
        Index("ix_comp_cand_business_status", "business_id", "verification_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(180), nullable=False)
    dedupe_fingerprint: Mapped[str] = mapped_column(String(200), nullable=False)
    business_type: Mapped[str] = mapped_column(String(60), nullable=False, default="supermarket", server_default=text("'supermarket'"))
    discovery_channel: Mapped[str] = mapped_column(String(30), nullable=False)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN", server_default=text("'IN'"))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    product_categories: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="discovered", server_default=text("'discovered'")
    )
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.50"), server_default=text("0.50"))
    confidence_label: Mapped[str] = mapped_column(String(12), nullable=False, default="medium", server_default=text("'medium'"))
    promoted_competitor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_competitors.id", ondelete="SET NULL"), nullable=True
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    raw_metadata_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CompetitorProductMatch(Base):
    """Multi-attribute product match classification between local SKU and competitor product."""

    __tablename__ = "competitor_product_matches"
    __table_args__ = (
        CheckConstraint(
            "match_classification IN ('exact', 'high_confidence_probable', 'low_confidence_probable', 'unmatched')",
            name="ck_comp_match_class",
        ),
        CheckConstraint("match_score BETWEEN 0 AND 100", name="ck_comp_match_score"),
        Index("ix_comp_matches_business_sku", "business_id", "local_sku"),
        Index("ix_comp_matches_business_comp", "business_id", "competitor_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    competitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("market_competitors.id", ondelete="CASCADE"), nullable=False
    )
    local_sku: Mapped[str] = mapped_column(String(100), nullable=False)
    competitor_sku: Mapped[str | None] = mapped_column(String(120), nullable=True)
    competitor_product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    gtin_ean_upc: Mapped[str | None] = mapped_column(String(64), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    package_size: Mapped[str | None] = mapped_column(String(80), nullable=True)
    match_classification: Mapped[str] = mapped_column(String(30), nullable=False)
    match_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    match_reasons_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    observed_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    in_stock: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_promotion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    promotion_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False, default="manual", server_default=text("'manual'"))
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
