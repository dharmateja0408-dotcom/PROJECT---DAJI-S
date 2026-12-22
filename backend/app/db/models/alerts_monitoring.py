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
    Integer,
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


class AlertRule(Base):
    """Configurable threshold rule for smart alert detection."""

    __tablename__ = "alert_rules"
    __table_args__ = (
        UniqueConstraint("business_id", "rule_key", name="uq_alert_rules_business_key"),
        CheckConstraint(
            "severity IN ('critical', 'high', 'medium', 'low', 'info')",
            name="ck_alert_rules_severity",
        ),
        Index("ix_alert_rules_business_enabled", "business_id", "enabled"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    rule_key: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    severity: Mapped[str] = mapped_column(String(15), nullable=False, default="medium", server_default=text("'medium'"))
    threshold_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    threshold_unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    config_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class BusinessAlert(Base):
    """Evidence-backed smart business alert with deduplication and resolution tracking."""

    __tablename__ = "business_alerts"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('critical', 'high', 'medium', 'low', 'info')",
            name="ck_business_alerts_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'dismissed')",
            name="ck_business_alerts_status",
        ),
        Index("ix_business_alerts_business_status_sev", "business_id", "status", "severity"),
        Index("ix_business_alerts_business_dedupe", "business_id", "dedupe_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    rule_key: Mapped[str] = mapped_column(String(80), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(220), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(15), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    source_freshness_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open", server_default=text("'open'"))
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AlertPreference(Base):
    """Per-user alert notification preferences within a business."""

    __tablename__ = "alert_preferences"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id", name="uq_alert_prefs_business_user"),
        CheckConstraint(
            "min_severity IN ('critical', 'high', 'medium', 'low', 'info')",
            name="ck_alert_prefs_min_sev",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    email_address: Mapped[str | None] = mapped_column(String(320), nullable=True)
    min_severity: Mapped[str] = mapped_column(String(15), nullable=False, default="low", server_default=text("'low'"))
    muted_categories_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class MonitoringRun(Base):
    """Audit record of each proactive backend monitoring execution."""

    __tablename__ = "monitoring_runs"
    __table_args__ = (
        CheckConstraint("run_type IN ('scheduled', 'manual', 'event_driven')", name="ck_monitoring_run_type"),
        CheckConstraint("status IN ('running', 'completed', 'failed', 'skipped')", name="ck_monitoring_run_status"),
        Index("ix_monitoring_runs_business_started", "business_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    run_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running", server_default=text("'running'"))
    checks_executed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    alerts_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    alerts_updated: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    findings_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OwnerBriefing(Base):
    """Daily contextual Intelligent Owner Briefing."""

    __tablename__ = "owner_briefings"
    __table_args__ = (
        Index("ix_owner_briefings_business_date", "business_id", "briefing_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    briefing_date: Mapped[date] = mapped_column(Date, nullable=False)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    headline: Mapped[str] = mapped_column(String(260), nullable=False)
    summary_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    highlights_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    risks_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    opportunities_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    recommended_actions_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    pending_decisions_json: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    since_last_visit_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    data_quality_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    generated_by: Mapped[str] = mapped_column(String(80), nullable=False, default="system", server_default=text("'system'"))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
