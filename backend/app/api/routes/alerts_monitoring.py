"""Upgrades 6 & 10 — Smart Alerts, Proactive Monitoring, and Owner Briefings API Routes."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import AlertPreference, AlertRule, BusinessAlert, BusinessMembership
from app.db.session import get_db
from app.services.inventory_safety import INVENTORY_ALERT_CATEGORIES, INVENTORY_REASON, is_inventory_alert
from app.services.alerts_engine import (
    ensure_default_rules,
    evaluate_business_alerts,
    list_alerts,
    update_alert_status,
)
from app.services.briefing_service import generate_owner_briefing, list_owner_briefings
from app.services.monitoring_worker import (
    get_monitoring_status,
    list_monitoring_runs,
    run_monitoring_cycle_for_business,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Alerts & Proactive Monitoring"])


class AlertStatusUpdate(BaseModel):
    status: str = Field(pattern="^(open|acknowledged|resolved|dismissed)$")
    note: str | None = Field(default=None, max_length=500)


class AlertRuleUpdate(BaseModel):
    enabled: bool | None = None
    severity: str | None = Field(default=None, pattern="^(critical|high|medium|low|info)$")
    threshold_value: Decimal | None = None


class AlertPrefUpdate(BaseModel):
    in_app_enabled: bool = True
    email_enabled: bool = False
    email_address: str | None = Field(default=None, max_length=320)
    min_severity: str = Field(default="low", pattern="^(critical|high|medium|low|info)$")
    muted_categories: list[str] = Field(default_factory=list)


def _ser_alert(a) -> dict:
    if is_inventory_alert(a.category):
        return {
            "id": str(a.id), "rule_key": a.rule_key, "category": a.category,
            "severity": "info", "title": "Unverified historical inventory alert",
            "summary": INVENTORY_REASON, "recommended_action": None, "evidence": {},
            "verification_status": "unverified", "source_freshness_at": None,
            "status": a.status, "occurrence_count": a.occurrence_count,
            "detected_at": a.detected_at.isoformat(), "last_seen_at": a.last_seen_at.isoformat(),
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            "resolution_note": a.resolution_note,
        }
    return {
        "id": str(a.id),
        "rule_key": a.rule_key,
        "category": a.category,
        "severity": a.severity,
        "title": a.title,
        "summary": a.summary,
        "recommended_action": a.recommended_action,
        "evidence": a.evidence_json or {},
        "source_freshness_at": a.source_freshness_at.isoformat() if a.source_freshness_at else None,
        "status": a.status,
        "occurrence_count": a.occurrence_count,
        "detected_at": a.detected_at.isoformat(),
        "last_seen_at": a.last_seen_at.isoformat(),
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "resolution_note": a.resolution_note,
    }


def _ser_briefing(b) -> dict:
    return {
        "id": str(b.id),
        "briefing_date": b.briefing_date.isoformat(),
        "period_start": b.period_start.isoformat() if b.period_start else None,
        "period_end": b.period_end.isoformat() if b.period_end else None,
        "headline": b.headline,
        "summary": b.summary_json,
        "highlights": b.highlights_json or [],
        "risks": b.risks_json or [],
        "opportunities": b.opportunities_json or [],
        "recommended_actions": b.recommended_actions_json or [],
        "pending_decisions": b.pending_decisions_json or [],
        "since_last_visit": b.since_last_visit_json or {},
        "data_quality": b.data_quality_json or {},
        "generated_by": b.generated_by,
        "generated_at": b.generated_at.isoformat(),
    }


@router.get("/{business_id}/alerts")
def read_alerts(
    business_id: uuid.UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    category: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rows = list_alerts(db, business_id=business_id, status=status_filter, severity=severity, category=category, limit=limit)
    unread_count = db.scalar(select(func.count(BusinessAlert.id)).where(
        BusinessAlert.business_id == business_id, BusinessAlert.status == "open",
        BusinessAlert.category.not_in(INVENTORY_ALERT_CATEGORIES),
    )) or 0
    return {"alerts": [_ser_alert(a) for a in rows], "open_count": unread_count}


@router.post("/{business_id}/alerts/evaluate")
def evaluate_alerts_endpoint(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    return evaluate_business_alerts(db, business_id=business_id)


@router.patch("/{business_id}/alerts/{alert_id}")
def update_alert_endpoint(
    business_id: uuid.UUID,
    alert_id: uuid.UUID,
    payload: AlertStatusUpdate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        alert = update_alert_status(
            db,
            business_id=business_id,
            alert_id=alert_id,
            user_id=current_user.id,
            new_status=payload.status,
            note=payload.note,
        )
        return _ser_alert(alert)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{business_id}/alerts/rules")
def read_alert_rules(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rules = ensure_default_rules(db, business_id=business_id)
    return {
        "rules": [
            {
                "id": str(r.id),
                "rule_key": r.rule_key,
                "category": r.category,
                "name": r.name,
                "description": r.description,
                "enabled": r.enabled,
                "severity": r.severity,
                "threshold_value": float(r.threshold_value) if r.threshold_value is not None else None,
                "threshold_unit": r.threshold_unit,
            }
            for r in rules
        ]
    }


@router.patch("/{business_id}/alerts/rules/{rule_key}")
def update_alert_rule(
    business_id: uuid.UUID,
    rule_key: str,
    payload: AlertRuleUpdate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    ensure_default_rules(db, business_id=business_id)
    rule = db.execute(
        select(AlertRule).where(AlertRule.business_id == business_id, AlertRule.rule_key == rule_key)
    ).scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail="Alert rule not found.")
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.threshold_value is not None:
        rule.threshold_value = payload.threshold_value
    rule.updated_by_user_id = current_user.id
    db.commit()
    db.refresh(rule)
    return {"rule_key": rule.rule_key, "enabled": rule.enabled, "severity": rule.severity, "threshold_value": float(rule.threshold_value) if rule.threshold_value is not None else None}


@router.get("/{business_id}/alerts/preferences")
def read_alert_prefs(
    business_id: uuid.UUID,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    pref = db.execute(
        select(AlertPreference).where(AlertPreference.business_id == business_id, AlertPreference.user_id == current_user.id)
    ).scalar_one_or_none()
    if pref is None:
        return {"in_app_enabled": True, "email_enabled": False, "email_address": current_user.email, "min_severity": "low", "muted_categories": []}
    return {
        "in_app_enabled": pref.in_app_enabled,
        "email_enabled": pref.email_enabled,
        "email_address": pref.email_address,
        "min_severity": pref.min_severity,
        "muted_categories": pref.muted_categories_json or [],
    }


@router.put("/{business_id}/alerts/preferences")
def save_alert_prefs(
    business_id: uuid.UUID,
    payload: AlertPrefUpdate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    pref = db.execute(
        select(AlertPreference).where(AlertPreference.business_id == business_id, AlertPreference.user_id == current_user.id)
    ).scalar_one_or_none()
    if pref is None:
        pref = AlertPreference(business_id=business_id, user_id=current_user.id)
        db.add(pref)
    pref.in_app_enabled = payload.in_app_enabled
    pref.email_enabled = payload.email_enabled
    pref.email_address = payload.email_address
    pref.min_severity = payload.min_severity
    pref.muted_categories_json = payload.muted_categories
    db.commit()
    return {"saved": True}


@router.get("/{business_id}/monitoring/status")
def read_monitoring_status(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
):
    return get_monitoring_status()


@router.post("/{business_id}/monitoring/run")
def trigger_monitoring_run(
    business_id: uuid.UUID,
    generate_briefing: bool = Query(default=True),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    run = run_monitoring_cycle_for_business(db, business_id=business_id, run_type="manual", generate_briefing=generate_briefing)
    return {
        "id": str(run.id),
        "status": run.status,
        "checks_executed": run.checks_executed,
        "alerts_created": run.alerts_created,
        "alerts_updated": run.alerts_updated,
        "findings": run.findings_json or {},
        "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


@router.get("/{business_id}/monitoring/runs")
def read_monitoring_runs(
    business_id: uuid.UUID,
    limit: int = Query(default=30, ge=1, le=100),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rows = list_monitoring_runs(db, business_id=business_id, limit=limit)
    return {
        "runs": [
            {
                "id": str(r.id),
                "run_type": r.run_type,
                "status": r.status,
                "checks_executed": r.checks_executed,
                "alerts_created": r.alerts_created,
                "alerts_updated": r.alerts_updated,
                "error_message": r.error_message,
                "started_at": r.started_at.isoformat(),
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            }
            for r in rows
        ]
    }


@router.get("/{business_id}/briefings")
def read_briefings(
    business_id: uuid.UUID,
    limit: int = Query(default=14, ge=1, le=60),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rows = list_owner_briefings(db, business_id=business_id, limit=limit)
    return {"briefings": [_ser_briefing(b) for b in rows]}


@router.post("/{business_id}/briefings/generate", status_code=status.HTTP_201_CREATED)
def generate_briefing_endpoint(
    business_id: uuid.UUID,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        b = generate_owner_briefing(db, business_id=business_id, generated_by=f"user:{current_user.id}")
        return _ser_briefing(b)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
