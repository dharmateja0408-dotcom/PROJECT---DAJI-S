import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IntegrationConnection(Base):
    """Configured external POS, e-commerce, accounting, supplier, or webhook connection."""

    __tablename__ = "integration_connections"
    __table_args__ = (
        UniqueConstraint("business_id", "display_name", name="uq_integration_conn_business_name"),
        CheckConstraint(
            "category IN ('pos', 'retail', 'inventory', 'ecommerce', 'accounting', 'supplier', 'marketplace', 'api', 'webhook', 'file')",
            name="ck_integration_conn_category",
        ),
        CheckConstraint(
            "status IN ('pending_auth', 'connected', 'error', 'disconnected', 'paused')",
            name="ck_integration_conn_status",
        ),
        CheckConstraint(
            "auth_type IN ('api_key', 'oauth2', 'basic', 'webhook_hmac', 'none')",
            name="ck_integration_conn_auth_type",
        ),
        CheckConstraint(
            "sync_schedule_minutes IS NULL OR sync_schedule_minutes BETWEEN 5 AND 10080",
            name="ck_integration_conn_schedule",
        ),
        Index("ix_integration_conn_business_status", "business_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    connector_key: Mapped[str] = mapped_column(String(60), nullable=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(
        String(25), nullable=False, default="pending_auth", server_default=text("'pending_auth'")
    )
    auth_type: Mapped[str] = mapped_column(String(25), nullable=False, default="api_key", server_default=text("'api_key'"))
    encrypted_credentials: Mapped[str | None] = mapped_column(Text, nullable=True)
    credential_hint: Mapped[str | None] = mapped_column(String(120), nullable=True)
    config_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    field_mapping_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    sync_schedule_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_freshness_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cursor_state: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class IntegrationSyncJob(Base):
    """History and diagnostics of every integration synchronization job."""

    __tablename__ = "integration_sync_jobs"
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('manual', 'scheduled', 'webhook', 'incremental', 'full', 'test')",
            name="ck_integration_sync_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'partial', 'failed', 'retrying')",
            name="ck_integration_sync_status",
        ),
        Index("ix_integration_sync_business_created", "business_id", "created_at"),
        Index("ix_integration_sync_conn_created", "connection_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False
    )
    job_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", server_default=text("'queued'"))
    records_received: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    records_imported: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    records_skipped_duplicate: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    records_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    cursor_before: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cursor_after: Mapped[str | None] = mapped_column(String(255), nullable=True)
    diagnostics_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class IntegrationWebhookEvent(Base):
    """Idempotent webhook ingestion ledger."""

    __tablename__ = "integration_webhook_events"
    __table_args__ = (
        UniqueConstraint("connection_id", "idempotency_key", name="uq_webhook_conn_idempotency"),
        CheckConstraint(
            "status IN ('received', 'processed', 'duplicate', 'failed')",
            name="ck_webhook_event_status",
        ),
        Index("ix_webhook_events_business_received", "business_id", "received_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("integration_connections.id", ondelete="CASCADE"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="received", server_default=text("'received'"))
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
