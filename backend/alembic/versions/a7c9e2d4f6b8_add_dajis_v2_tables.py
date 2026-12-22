"""add DAJIS 2.0 platform tables

Revision ID: a7c9e2d4f6b8
Revises: f3a9c2d7e1b5
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "a7c9e2d4f6b8"
down_revision: Union[str, Sequence[str], None] = "f3a9c2d7e1b5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stores",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("store_type", sa.String(20), nullable=False, server_default="physical"),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("region", sa.String(120), nullable=True),
        sa.Column("country_code", sa.String(2), nullable=False, server_default="IN"),
        sa.Column("timezone", sa.String(80), nullable=False, server_default="Asia/Kolkata"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("settings_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "code", name="uq_stores_business_code"),
        sa.UniqueConstraint("business_id", "id", name="uq_stores_business_id_id"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_stores_name_nonempty"),
        sa.CheckConstraint("length(trim(code)) > 0", name="ck_stores_code_nonempty"),
        sa.CheckConstraint("store_type IN ('physical', 'warehouse', 'online', 'hybrid')", name="ck_stores_type"),
        sa.CheckConstraint("length(country_code) = 2 AND country_code = upper(country_code)", name="ck_stores_country_code"),
    )
    op.create_index("ix_stores_business_active", "stores", ["business_id", "is_active"])

    op.create_table(
        "store_inventory_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("quantity_on_hand", sa.Numeric(14, 3), nullable=False),
        sa.Column("reserved_quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("incoming_quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("wastage_quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("reorder_level", sa.Numeric(14, 3), nullable=True),
        sa.Column("unit_cost", sa.Numeric(14, 2), nullable=True),
        sa.Column("batch_number", sa.String(80), nullable=True),
        sa.Column("lot_number", sa.String(80), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("source", sa.String(40), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_store_inv_qty_nonneg"),
        sa.CheckConstraint("reserved_quantity >= 0", name="ck_store_inv_reserved_nonneg"),
        sa.CheckConstraint("incoming_quantity >= 0", name="ck_store_inv_incoming_nonneg"),
        sa.CheckConstraint("wastage_quantity >= 0", name="ck_store_inv_wastage_nonneg"),
        sa.CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_store_inv_cost_nonneg"),
    )
    op.create_index("ix_store_inv_business_store_date", "store_inventory_snapshots", ["business_id", "store_id", "snapshot_date"])
    op.create_index("ix_store_inv_business_sku_expiry", "store_inventory_snapshots", ["business_id", "sku", "expiry_date"])

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("resource_type", sa.String(80), nullable=False),
        sa.Column("resource_id", sa.String(120), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("details_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_logs_business_created", "audit_logs", ["business_id", "created_at"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    op.create_table(
        "integration_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("connector_key", sa.String(60), nullable=False),
        sa.Column("display_name", sa.String(150), nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("status", sa.String(25), nullable=False, server_default="pending_auth"),
        sa.Column("auth_type", sa.String(25), nullable=False, server_default="api_key"),
        sa.Column("encrypted_credentials", sa.Text(), nullable=True),
        sa.Column("credential_hint", sa.String(120), nullable=True),
        sa.Column("config_json", postgresql.JSONB(), nullable=True),
        sa.Column("field_mapping_json", postgresql.JSONB(), nullable=True),
        sa.Column("sync_schedule_minutes", sa.Integer(), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_freshness_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("cursor_state", sa.String(255), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "display_name", name="uq_integration_conn_business_name"),
        sa.CheckConstraint(
            "category IN ('pos', 'retail', 'inventory', 'ecommerce', 'accounting', 'supplier', 'marketplace', 'api', 'webhook', 'file')",
            name="ck_integration_conn_category",
        ),
        sa.CheckConstraint(
            "status IN ('pending_auth', 'connected', 'error', 'disconnected', 'paused')",
            name="ck_integration_conn_status",
        ),
        sa.CheckConstraint(
            "auth_type IN ('api_key', 'oauth2', 'basic', 'webhook_hmac', 'none')",
            name="ck_integration_conn_auth_type",
        ),
        sa.CheckConstraint(
            "sync_schedule_minutes IS NULL OR sync_schedule_minutes BETWEEN 5 AND 10080",
            name="ck_integration_conn_schedule",
        ),
    )
    op.create_index("ix_integration_conn_business_status", "integration_connections", ["business_id", "status"])

    op.create_table(
        "integration_sync_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connection_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="queued"),
        sa.Column("records_received", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_imported", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_skipped_duplicate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cursor_before", sa.String(255), nullable=True),
        sa.Column("cursor_after", sa.String(255), nullable=True),
        sa.Column("diagnostics_json", postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("job_type IN ('manual', 'scheduled', 'webhook', 'incremental', 'full', 'test')", name="ck_integration_sync_type"),
        sa.CheckConstraint("status IN ('queued', 'running', 'succeeded', 'partial', 'failed', 'retrying')", name="ck_integration_sync_status"),
    )
    op.create_index("ix_integration_sync_business_created", "integration_sync_jobs", ["business_id", "created_at"])
    op.create_index("ix_integration_sync_conn_created", "integration_sync_jobs", ["connection_id", "created_at"])

    op.create_table(
        "integration_webhook_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("connection_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idempotency_key", sa.String(180), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("status", sa.String(20), nullable=False, server_default="received"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("connection_id", "idempotency_key", name="uq_webhook_conn_idempotency"),
        sa.CheckConstraint("status IN ('received', 'processed', 'duplicate', 'failed')", name="ck_webhook_event_status"),
    )
    op.create_index("ix_webhook_events_business_received", "integration_webhook_events", ["business_id", "received_at"])

    op.create_table(
        "suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("normalized_name", sa.String(150), nullable=False),
        sa.Column("contact_email", sa.String(200), nullable=True),
        sa.Column("contact_phone", sa.String(50), nullable=True),
        sa.Column("default_lead_time_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("reliability_score", sa.Numeric(5, 2), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "normalized_name", name="uq_suppliers_business_name"),
        sa.CheckConstraint("default_lead_time_days BETWEEN 0 AND 365", name="ck_suppliers_lead_time"),
    )
    op.create_index("ix_suppliers_business_active", "suppliers", ["business_id", "is_active"])

    op.create_table(
        "purchase_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("po_number", sa.String(80), nullable=False),
        sa.Column("status", sa.String(25), nullable=False, server_default="draft"),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("received_date", sa.Date(), nullable=True),
        sa.Column("total_cost", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "po_number", name="uq_po_business_number"),
        sa.CheckConstraint("status IN ('draft', 'ordered', 'partially_received', 'received', 'cancelled')", name="ck_po_status"),
        sa.CheckConstraint("total_cost >= 0", name="ck_po_total_cost_nonneg"),
    )
    op.create_index("ix_po_business_status", "purchase_orders", ["business_id", "status"])

    op.create_table(
        "purchase_order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("ordered_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("received_quantity", sa.Numeric(14, 3), nullable=False, server_default="0"),
        sa.Column("unit_cost", sa.Numeric(14, 2), nullable=False),
        sa.CheckConstraint("ordered_quantity > 0", name="ck_po_item_ordered_pos"),
        sa.CheckConstraint("received_quantity >= 0", name="ck_po_item_received_nonneg"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_po_item_cost_nonneg"),
    )
    op.create_index("ix_po_items_po", "purchase_order_items", ["purchase_order_id"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("movement_type", sa.String(25), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(14, 3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(14, 2), nullable=True),
        sa.Column("batch_number", sa.String(80), nullable=True),
        sa.Column("lot_number", sa.String(80), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("reference_type", sa.String(40), nullable=True),
        sa.Column("reference_id", sa.String(120), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "movement_type IN ('purchase', 'sale', 'return', 'adjustment', 'transfer_in', 'transfer_out', 'wastage', 'expiry', 'reserved', 'released')",
            name="ck_inv_movement_type",
        ),
    )
    op.create_index("ix_inv_movements_business_sku_date", "inventory_movements", ["business_id", "sku", "occurred_at"])
    op.create_index("ix_inv_movements_business_expiry", "inventory_movements", ["business_id", "expiry_date"])

    op.create_table(
        "customer_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("external_customer_id", sa.String(120), nullable=False),
        sa.Column("display_label", sa.String(120), nullable=True),
        sa.Column("email_masked", sa.String(120), nullable=True),
        sa.Column("phone_masked", sa.String(40), nullable=True),
        sa.Column("consent_status", sa.String(20), nullable=False, server_default="unknown"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "external_customer_id", name="uq_customer_business_ext_id"),
    )
    op.create_index("ix_customer_records_business_last_seen", "customer_records", ["business_id", "last_seen_at"])

    op.create_table(
        "customer_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("customer_records.id", ondelete="CASCADE"), nullable=False),
        sa.Column("transaction_id", sa.String(120), nullable=False),
        sa.Column("transaction_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gross_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("net_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("estimated_cost", sa.Numeric(14, 2), nullable=True),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_return", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("channel", sa.String(30), nullable=False, server_default="in_store"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "transaction_id", name="uq_customer_tx_business_txid"),
        sa.CheckConstraint("net_amount >= 0", name="ck_customer_tx_net_nonneg"),
        sa.CheckConstraint("item_count >= 0", name="ck_customer_tx_items_nonneg"),
    )
    op.create_index("ix_customer_tx_business_customer_date", "customer_transactions", ["business_id", "customer_id", "transaction_date"])
    op.create_index("ix_customer_tx_business_date", "customer_transactions", ["business_id", "transaction_date"])

    op.create_table(
        "pricing_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("old_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("new_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("cost_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("discount_percent", sa.Numeric(6, 2), nullable=True),
        sa.Column("reason", sa.String(255), nullable=True),
        sa.Column("source", sa.String(40), nullable=False, server_default="manual"),
        sa.Column("effective_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("new_price >= 0", name="ck_pricing_hist_new_nonneg"),
    )
    op.create_index("ix_pricing_hist_business_sku_from", "pricing_history", ["business_id", "sku", "effective_from"])

    op.create_table(
        "pricing_scenarios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sku", sa.String(100), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("current_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("proposed_price", sa.Numeric(14, 2), nullable=False),
        sa.Column("cost_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("assumed_elasticity", sa.Numeric(8, 4), nullable=True),
        sa.Column("elasticity_source", sa.String(40), nullable=False, server_default="user_assumption"),
        sa.Column("baseline_daily_units", sa.Numeric(14, 3), nullable=True),
        sa.Column("estimated_demand_delta_pct", sa.Numeric(8, 2), nullable=True),
        sa.Column("estimated_revenue_delta", sa.Numeric(14, 2), nullable=True),
        sa.Column("estimated_profit_delta", sa.Numeric(14, 2), nullable=True),
        sa.Column("assumptions_json", postgresql.JSONB(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("requires_owner_approval", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("current_price >= 0 AND proposed_price >= 0", name="ck_pricing_scen_nonneg"),
        sa.CheckConstraint("status IN ('draft', 'reviewed', 'approved', 'rejected', 'archived')", name="ck_pricing_scen_status"),
    )
    op.create_index("ix_pricing_scen_business_sku", "pricing_scenarios", ["business_id", "sku"])

    op.create_table(
        "competitor_candidates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("normalized_name", sa.String(180), nullable=False),
        sa.Column("dedupe_fingerprint", sa.String(200), nullable=False),
        sa.Column("business_type", sa.String(60), nullable=False, server_default="supermarket"),
        sa.Column("discovery_channel", sa.String(30), nullable=False),
        sa.Column("address", sa.String(300), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("region", sa.String(120), nullable=True),
        sa.Column("country_code", sa.String(2), nullable=False, server_default="IN"),
        sa.Column("latitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("longitude", sa.Numeric(9, 6), nullable=True),
        sa.Column("website_url", sa.String(500), nullable=True),
        sa.Column("product_categories", postgresql.JSONB(), nullable=True),
        sa.Column("source_name", sa.String(120), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("verification_status", sa.String(20), nullable=False, server_default="discovered"),
        sa.Column("confidence_score", sa.Numeric(5, 2), nullable=False, server_default="0.50"),
        sa.Column("confidence_label", sa.String(12), nullable=False, server_default="medium"),
        sa.Column("promoted_competitor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("market_competitors.id", ondelete="SET NULL"), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(500), nullable=True),
        sa.Column("raw_metadata_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "dedupe_fingerprint", name="uq_comp_cand_business_fp"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_comp_cand_name_nonempty"),
        sa.CheckConstraint(
            "discovery_channel IN ('nearby_physical', 'online_retailer', 'marketplace', 'local_chain', 'manual', 'public_api')",
            name="ck_comp_cand_channel",
        ),
        sa.CheckConstraint("verification_status IN ('discovered', 'verified', 'approved', 'rejected', 'paused')", name="ck_comp_cand_status"),
        sa.CheckConstraint("confidence_label IN ('high', 'medium', 'low')", name="ck_comp_cand_conf_label"),
    )
    op.create_index("ix_comp_cand_business_status", "competitor_candidates", ["business_id", "verification_status"])

    op.create_table(
        "competitor_product_matches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("competitor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("market_competitors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("local_sku", sa.String(100), nullable=False),
        sa.Column("competitor_sku", sa.String(120), nullable=True),
        sa.Column("competitor_product_name", sa.String(255), nullable=False),
        sa.Column("gtin_ean_upc", sa.String(64), nullable=True),
        sa.Column("brand", sa.String(120), nullable=True),
        sa.Column("package_size", sa.String(80), nullable=True),
        sa.Column("match_classification", sa.String(30), nullable=False),
        sa.Column("match_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("match_reasons_json", postgresql.JSONB(), nullable=True),
        sa.Column("observed_price", sa.Numeric(14, 2), nullable=True),
        sa.Column("currency_code", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("in_stock", sa.Boolean(), nullable=True),
        sa.Column("is_promotion", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("promotion_text", sa.Text(), nullable=True),
        sa.Column("source_name", sa.String(120), nullable=False, server_default="manual"),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "match_classification IN ('exact', 'high_confidence_probable', 'low_confidence_probable', 'unmatched')",
            name="ck_comp_match_class",
        ),
        sa.CheckConstraint("match_score BETWEEN 0 AND 100", name="ck_comp_match_score"),
    )
    op.create_index("ix_comp_matches_business_sku", "competitor_product_matches", ["business_id", "local_sku"])
    op.create_index("ix_comp_matches_business_comp", "competitor_product_matches", ["business_id", "competitor_id"])

    op.create_table(
        "alert_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_key", sa.String(80), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("severity", sa.String(15), nullable=False, server_default="medium"),
        sa.Column("threshold_value", sa.Numeric(14, 4), nullable=True),
        sa.Column("threshold_unit", sa.String(30), nullable=True),
        sa.Column("config_json", postgresql.JSONB(), nullable=True),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "rule_key", name="uq_alert_rules_business_key"),
        sa.CheckConstraint("severity IN ('critical', 'high', 'medium', 'low', 'info')", name="ck_alert_rules_severity"),
    )
    op.create_index("ix_alert_rules_business_enabled", "alert_rules", ["business_id", "enabled"])

    op.create_table(
        "business_alerts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("rule_key", sa.String(80), nullable=False),
        sa.Column("dedupe_key", sa.String(220), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("severity", sa.String(15), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=True),
        sa.Column("evidence_json", postgresql.JSONB(), nullable=True),
        sa.Column("source_freshness_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("acknowledged_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.String(500), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("severity IN ('critical', 'high', 'medium', 'low', 'info')", name="ck_business_alerts_severity"),
        sa.CheckConstraint("status IN ('open', 'acknowledged', 'resolved', 'dismissed')", name="ck_business_alerts_status"),
    )
    op.create_index("ix_business_alerts_business_status_sev", "business_alerts", ["business_id", "status", "severity"])
    op.create_index("ix_business_alerts_business_dedupe", "business_alerts", ["business_id", "dedupe_key"])

    op.create_table(
        "alert_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("email_address", sa.String(320), nullable=True),
        sa.Column("min_severity", sa.String(15), nullable=False, server_default="low"),
        sa.Column("muted_categories_json", postgresql.JSONB(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", "user_id", name="uq_alert_prefs_business_user"),
        sa.CheckConstraint("min_severity IN ('critical', 'high', 'medium', 'low', 'info')", name="ck_alert_prefs_min_sev"),
    )

    op.create_table(
        "monitoring_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("checks_executed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("alerts_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("alerts_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("findings_json", postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("run_type IN ('scheduled', 'manual', 'event_driven')", name="ck_monitoring_run_type"),
        sa.CheckConstraint("status IN ('running', 'completed', 'failed', 'skipped')", name="ck_monitoring_run_status"),
    )
    op.create_index("ix_monitoring_runs_business_started", "monitoring_runs", ["business_id", "started_at"])

    op.create_table(
        "owner_briefings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("briefing_date", sa.Date(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("headline", sa.String(260), nullable=False),
        sa.Column("summary_json", postgresql.JSONB(), nullable=False),
        sa.Column("highlights_json", postgresql.JSONB(), nullable=True),
        sa.Column("risks_json", postgresql.JSONB(), nullable=True),
        sa.Column("opportunities_json", postgresql.JSONB(), nullable=True),
        sa.Column("recommended_actions_json", postgresql.JSONB(), nullable=True),
        sa.Column("pending_decisions_json", postgresql.JSONB(), nullable=True),
        sa.Column("since_last_visit_json", postgresql.JSONB(), nullable=True),
        sa.Column("data_quality_json", postgresql.JSONB(), nullable=True),
        sa.Column("generated_by", sa.String(40), nullable=False, server_default="system"),
        sa.Column("generated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_owner_briefings_business_date", "owner_briefings", ["business_id", "briefing_date"])

    op.create_table(
        "intelligence_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(80), nullable=False, server_default="general_analysis"),
        sa.Column("execution_plan_json", postgresql.JSONB(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        sa.Column("unified_answer", sa.Text(), nullable=True),
        sa.Column("structured_answer_json", postgresql.JSONB(), nullable=True),
        sa.Column("conflicts_json", postgresql.JSONB(), nullable=True),
        sa.Column("data_limitations_json", postgresql.JSONB(), nullable=True),
        sa.Column("confidence_label", sa.String(20), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('planned', 'running', 'completed', 'partial', 'failed')", name="ck_intel_runs_status"),
    )
    op.create_index("ix_intel_runs_business_created", "intelligence_runs", ["business_id", "created_at"])

    op.create_table(
        "intelligence_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("specialist_key", sa.String(40), nullable=False),
        sa.Column("task_title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("depends_on_json", postgresql.JSONB(), nullable=True),
        sa.Column("inputs_json", postgresql.JSONB(), nullable=True),
        sa.Column("outputs_json", postgresql.JSONB(), nullable=True),
        sa.Column("evidence_json", postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'skipped')", name="ck_intel_tasks_status"),
    )
    op.create_index("ix_intel_tasks_run_specialist", "intelligence_tasks", ["run_id", "specialist_key"])

    op.create_table(
        "collaboration_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("intelligence_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(60), nullable=False),
        sa.Column("specialist_key", sa.String(40), nullable=True),
        sa.Column("payload_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_collab_events_run_seq", "collaboration_events", ["run_id", "sequence_number"])

    op.create_table(
        "voice_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("language_code", sa.String(8), nullable=False, server_default="en"),
        sa.Column("detected_language", sa.String(12), nullable=True),
        sa.Column("transcript_text", sa.Text(), nullable=False),
        sa.Column("response_text", sa.Text(), nullable=False),
        sa.Column("stt_provider", sa.String(40), nullable=False, server_default="browser_web_speech"),
        sa.Column("tts_provider", sa.String(40), nullable=False, server_default="browser_speech_synthesis"),
        sa.Column("status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("language_code IN ('en', 'te', 'hi', 'auto')", name="ck_voice_sessions_lang"),
        sa.CheckConstraint("status IN ('completed', 'fallback_text', 'error')", name="ck_voice_sessions_status"),
    )
    op.create_index("ix_voice_sessions_business_user_created", "voice_sessions", ["business_id", "user_id", "created_at"])


def downgrade() -> None:
    op.drop_table("voice_sessions")
    op.drop_table("collaboration_events")
    op.drop_table("intelligence_tasks")
    op.drop_table("intelligence_runs")
    op.drop_table("owner_briefings")
    op.drop_table("monitoring_runs")
    op.drop_table("alert_preferences")
    op.drop_table("business_alerts")
    op.drop_table("alert_rules")
    op.drop_table("competitor_product_matches")
    op.drop_table("competitor_candidates")
    op.drop_table("pricing_scenarios")
    op.drop_table("pricing_history")
    op.drop_table("customer_transactions")
    op.drop_table("customer_records")
    op.drop_table("inventory_movements")
    op.drop_table("purchase_order_items")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")
    op.drop_table("integration_webhook_events")
    op.drop_table("integration_sync_jobs")
    op.drop_table("integration_connections")
    op.drop_table("audit_logs")
    op.drop_table("store_inventory_snapshots")
    op.drop_table("stores")
