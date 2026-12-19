"""add market intelligence foundations

Revision ID: d4a8e6c1f902
Revises: c8e4f29a15b7
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d4a8e6c1f902"
down_revision: Union[str, Sequence[str], None] = "c8e4f29a15b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "market_competitors",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("normalized_name", sa.String(length=150), nullable=False),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("country_code", sa.String(length=2), server_default=sa.text("'IN'"), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_market_competitor_name_nonempty"),
        sa.CheckConstraint("length(country_code) = 2 AND country_code = upper(country_code)", name="ck_market_competitor_country_code"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "normalized_name", name="uq_market_competitors_business_name"),
        sa.UniqueConstraint("business_id", "id", name="uq_market_competitors_business_id_id"),
    )
    op.create_index("ix_market_competitors_business_active", "market_competitors", ["business_id", "is_active"])

    op.create_table(
        "market_data_sources",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("normalized_name", sa.String(length=150), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("terms_url", sa.String(length=500), nullable=True),
        sa.Column("attribution_text", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_market_source_name_nonempty"),
        sa.CheckConstraint("source_type IN ('manual', 'csv_upload', 'public_api', 'licensed_feed', 'internal_reference')", name="ck_market_source_type"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "normalized_name", name="uq_market_sources_business_name"),
        sa.UniqueConstraint("business_id", "id", name="uq_market_sources_business_id_id"),
    )
    op.create_index("ix_market_sources_business_active", "market_data_sources", ["business_id", "is_active"])

    op.create_table(
        "competitor_product_mappings",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("competitor_id", sa.UUID(), nullable=False),
        sa.Column("local_sku", sa.String(length=100), nullable=False),
        sa.Column("competitor_sku", sa.String(length=120), nullable=False),
        sa.Column("competitor_product_name", sa.String(length=255), nullable=False),
        sa.Column("match_method", sa.String(length=30), server_default=sa.text("'manual'"), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("length(trim(local_sku)) > 0", name="ck_market_mapping_local_sku_nonempty"),
        sa.CheckConstraint("length(trim(competitor_sku)) > 0", name="ck_market_mapping_competitor_sku_nonempty"),
        sa.CheckConstraint("length(trim(competitor_product_name)) > 0", name="ck_market_mapping_product_name_nonempty"),
        sa.CheckConstraint("match_method IN ('manual', 'exact_sku', 'barcode', 'normalized_name')", name="ck_market_mapping_match_method"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["business_id", "competitor_id"], ["market_competitors.business_id", "market_competitors.id"], ondelete="CASCADE", name="fk_market_mapping_business_competitor"),
        sa.ForeignKeyConstraint(["business_id", "local_sku"], ["products.business_id", "products.sku"], ondelete="CASCADE", name="fk_market_mapping_business_product"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "competitor_id", "competitor_sku", name="uq_market_mapping_competitor_listing"),
        sa.UniqueConstraint("business_id", "id", name="uq_market_mapping_business_id_id"),
    )
    op.create_index("ix_market_mapping_business_competitor", "competitor_product_mappings", ["business_id", "competitor_id"])
    op.create_index("ix_market_mapping_business_local_sku", "competitor_product_mappings", ["business_id", "local_sku"])

    op.create_table(
        "market_observations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("competitor_id", sa.UUID(), nullable=False),
        sa.Column("source_id", sa.UUID(), nullable=False),
        sa.Column("mapping_id", sa.UUID(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("observed_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("price_unit", sa.String(length=30), nullable=False),
        sa.Column("is_promotion", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("promotion_description", sa.String(length=500), nullable=True),
        sa.Column("source_reference_url", sa.String(length=500), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("verification_status", sa.String(length=20), server_default=sa.text("'unverified'"), nullable=False),
        sa.Column("verified_by_user_id", sa.UUID(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_note", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.CheckConstraint("observed_price > 0", name="ck_market_observation_price_positive"),
        sa.CheckConstraint("length(currency_code) = 3 AND currency_code = upper(currency_code)", name="ck_market_observation_currency_code"),
        sa.CheckConstraint("length(trim(price_unit)) > 0", name="ck_market_observation_price_unit_nonempty"),
        sa.CheckConstraint("verification_status IN ('unverified', 'verified', 'rejected')", name="ck_market_observation_verification_status"),
        sa.CheckConstraint("(verification_status = 'unverified' AND verified_by_user_id IS NULL AND verified_at IS NULL) OR (verification_status IN ('verified', 'rejected') AND verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)", name="ck_market_observation_verification_consistency"),
        sa.CheckConstraint("verification_status <> 'rejected' OR (verification_note IS NOT NULL AND length(trim(verification_note)) > 0)", name="ck_market_observation_rejection_note"),
        sa.CheckConstraint("is_promotion = false OR (promotion_description IS NOT NULL AND length(trim(promotion_description)) > 0)", name="ck_market_observation_promotion_description"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["business_id", "competitor_id"], ["market_competitors.business_id", "market_competitors.id"], ondelete="CASCADE", name="fk_market_observation_business_competitor"),
        sa.ForeignKeyConstraint(["business_id", "source_id"], ["market_data_sources.business_id", "market_data_sources.id"], ondelete="RESTRICT", name="fk_market_observation_business_source"),
        sa.ForeignKeyConstraint(["business_id", "mapping_id"], ["competitor_product_mappings.business_id", "competitor_product_mappings.id"], ondelete="RESTRICT", name="fk_market_observation_business_mapping"),
        sa.ForeignKeyConstraint(["verified_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_market_observations_business_observed", "market_observations", ["business_id", "observed_at"])
    op.create_index("ix_market_observations_business_competitor_date", "market_observations", ["business_id", "competitor_id", "observed_at"])
    op.create_index("ix_market_observations_business_mapping_date", "market_observations", ["business_id", "mapping_id", "observed_at"])
    op.create_index("ix_market_observations_business_verification", "market_observations", ["business_id", "verification_status"])


def downgrade() -> None:
    bind = op.get_bind()
    observation_count = bind.scalar(sa.text("SELECT COUNT(*) FROM market_observations"))
    if observation_count:
        raise RuntimeError(
            f"Cannot downgrade market intelligence foundation: found {observation_count} market observation(s). "
            "Export the required observations and explicitly remove dependent market records before retrying. No schema changes were made."
        )
    op.drop_index("ix_market_observations_business_verification", table_name="market_observations")
    op.drop_index("ix_market_observations_business_mapping_date", table_name="market_observations")
    op.drop_index("ix_market_observations_business_competitor_date", table_name="market_observations")
    op.drop_index("ix_market_observations_business_observed", table_name="market_observations")
    op.drop_table("market_observations")
    op.drop_index("ix_market_mapping_business_local_sku", table_name="competitor_product_mappings")
    op.drop_index("ix_market_mapping_business_competitor", table_name="competitor_product_mappings")
    op.drop_table("competitor_product_mappings")
    op.drop_index("ix_market_sources_business_active", table_name="market_data_sources")
    op.drop_table("market_data_sources")
    op.drop_index("ix_market_competitors_business_active", table_name="market_competitors")
    op.drop_table("market_competitors")
