"""Immutable audit logging service for security and business actions."""

import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import AuditLog


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    business_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    resource_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    summary: str | None = None,
    details: dict[str, Any] | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append an immutable audit log entry without exposing secrets."""
    safe_details = None
    if details:
        redacted_keys = {"password", "secret", "token", "api_key", "credential", "authorization"}
        safe_details = {
            k: ("***REDACTED***" if any(rk in k.lower() for rk in redacted_keys) else v)
            for k, v in details.items()
        }

    entry = AuditLog(
        business_id=business_id,
        user_id=user_id,
        action=action[:100],
        resource_type=resource_type[:80],
        resource_id=str(resource_id)[:120] if resource_id else None,
        ip_address=ip_address[:64] if ip_address else None,
        user_agent=user_agent[:255] if user_agent else None,
        summary=summary,
        details_json=safe_details,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry


def list_audit_events(
    db: Session,
    *,
    business_id: uuid.UUID,
    limit: int = 100,
    action_prefix: str | None = None,
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.business_id == business_id)
    if action_prefix:
        stmt = stmt.where(AuditLog.action.like(f"{action_prefix}%"))
    stmt = stmt.order_by(desc(AuditLog.created_at)).limit(min(max(limit, 1), 500))
    return list(db.execute(stmt).scalars().all())
