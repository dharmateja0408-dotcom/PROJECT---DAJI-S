import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MarketCompetitor(Base):
    __tablename__ = "market_competitors"

    __table_args__ = (
        UniqueConstraint(
            "business_id", "normalized_name",
            name="uq_market_competitors_business_name",
        ),
        UniqueConstraint(
            "business_id", "id",
            name="uq_market_competitors_business_id_id",
        ),
        CheckConstraint("length(trim(name)) > 0", name="ck_market_competitor_name_nonempty"),
        CheckConstraint("length(country_code) = 2 AND country_code = upper(country_code)", name="ck_market_competitor_country_code"),
        Index("ix_market_competitors_business_active", "business_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(150), nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN", server_default=text("'IN'"))
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class MarketDataSource(Base):
    __tablename__ = "market_data_sources"

    __table_args__ = (
        UniqueConstraint("business_id", "normalized_name", name="uq_market_sources_business_name"),
        UniqueConstraint("business_id", "id", name="uq_market_sources_business_id_id"),
        CheckConstraint("length(trim(name)) > 0", name="ck_market_source_name_nonempty"),
        CheckConstraint(
            "source_type IN ('manual', 'csv_upload', 'public_api', 'licensed_feed', 'internal_reference')",
            name="ck_market_source_type",
        ),
        Index("ix_market_sources_business_active", "business_id", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    terms_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attribution_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class CompetitorProductMapping(Base):
    __tablename__ = "competitor_product_mappings"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "competitor_id"],
            ["market_competitors.business_id", "market_competitors.id"],
            ondelete="CASCADE", name="fk_market_mapping_business_competitor",
        ),
        ForeignKeyConstraint(
            ["business_id", "local_sku"],
            ["products.business_id", "products.sku"],
            ondelete="CASCADE", name="fk_market_mapping_business_product",
        ),
        UniqueConstraint(
            "business_id", "competitor_id", "competitor_sku",
            name="uq_market_mapping_competitor_listing",
        ),
        UniqueConstraint("business_id", "id", name="uq_market_mapping_business_id_id"),
        CheckConstraint("length(trim(local_sku)) > 0", name="ck_market_mapping_local_sku_nonempty"),
        CheckConstraint("length(trim(competitor_sku)) > 0", name="ck_market_mapping_competitor_sku_nonempty"),
        CheckConstraint("length(trim(competitor_product_name)) > 0", name="ck_market_mapping_product_name_nonempty"),
        CheckConstraint("match_method IN ('manual', 'exact_sku', 'barcode', 'normalized_name')", name="ck_market_mapping_match_method"),
        Index("ix_market_mapping_business_competitor", "business_id", "competitor_id"),
        Index("ix_market_mapping_business_local_sku", "business_id", "local_sku"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    competitor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    local_sku: Mapped[str] = mapped_column(String(100), nullable=False)
    competitor_sku: Mapped[str] = mapped_column(String(120), nullable=False)
    competitor_product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    match_method: Mapped[str] = mapped_column(String(30), nullable=False, default="manual", server_default=text("'manual'"))
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MarketObservation(Base):
    """Immutable observed market facts; verification metadata is set once."""

    __tablename__ = "market_observations"

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "competitor_id"],
            ["market_competitors.business_id", "market_competitors.id"],
            ondelete="CASCADE", name="fk_market_observation_business_competitor",
        ),
        ForeignKeyConstraint(
            ["business_id", "source_id"],
            ["market_data_sources.business_id", "market_data_sources.id"],
            ondelete="RESTRICT", name="fk_market_observation_business_source",
        ),
        ForeignKeyConstraint(
            ["business_id", "mapping_id"],
            ["competitor_product_mappings.business_id", "competitor_product_mappings.id"],
            ondelete="RESTRICT", name="fk_market_observation_business_mapping",
        ),
        CheckConstraint("observed_price > 0", name="ck_market_observation_price_positive"),
        CheckConstraint("length(currency_code) = 3 AND currency_code = upper(currency_code)", name="ck_market_observation_currency_code"),
        CheckConstraint("length(trim(price_unit)) > 0", name="ck_market_observation_price_unit_nonempty"),
        CheckConstraint("verification_status IN ('unverified', 'verified', 'rejected')", name="ck_market_observation_verification_status"),
        CheckConstraint(
            "(verification_status = 'unverified' AND verified_by_user_id IS NULL AND verified_at IS NULL) OR "
            "(verification_status IN ('verified', 'rejected') AND verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)",
            name="ck_market_observation_verification_consistency",
        ),
        CheckConstraint(
            "verification_status <> 'rejected' OR (verification_note IS NOT NULL AND length(trim(verification_note)) > 0)",
            name="ck_market_observation_rejection_note",
        ),
        CheckConstraint(
            "is_promotion = false OR (promotion_description IS NOT NULL AND length(trim(promotion_description)) > 0)",
            name="ck_market_observation_promotion_description",
        ),
        Index("ix_market_observations_business_observed", "business_id", "observed_at"),
        Index("ix_market_observations_business_competitor_date", "business_id", "competitor_id", "observed_at"),
        Index("ix_market_observations_business_mapping_date", "business_id", "mapping_id", "observed_at"),
        Index("ix_market_observations_business_verification", "business_id", "verification_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    competitor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    mapping_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    observed_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    price_unit: Mapped[str] = mapped_column(String(30), nullable=False)
    is_promotion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    promotion_description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_reference_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unverified", server_default=text("'unverified'"))
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
