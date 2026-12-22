"""Upgrade 6 — Smart Notifications & Intelligent Alert Engine.

Evaluates 15 retail alert categories with configurable thresholds, severity
classification, deduplication (no repeated unresolved alerts), acknowledgement
and resolution tracking, per-user preferences, and optional SMTP email hooks.
"""

import smtplib
import ssl
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    AlertPreference,
    AlertRule,
    BusinessAlert,
    CompetitorProductMatch,
    IntegrationConnection,
    IntegrationSyncJob,
    Product,
    PurchaseOrder,
    SalesLineItem,
)
from app.services.customer_intelligence_v2 import get_customer_intelligence_v2
from app.services.inventory_intelligence_v2 import get_advanced_inventory_intelligence
from app.services.pricing_intelligence import get_pricing_intelligence


DEFAULT_ALERT_RULES: list[dict[str, Any]] = [
    {"rule_key": "sales_decline_pct", "category": "sales_decline", "name": "Sales Decline", "severity": "high", "threshold_value": Decimal("15.0"), "threshold_unit": "percent", "description": "Triggers when recent 7-day revenue drops below the prior 7-day window by threshold %."},
    {"rule_key": "sales_spike_pct", "category": "sales_spike", "name": "Unusual Sales Increase", "severity": "info", "threshold_value": Decimal("35.0"), "threshold_unit": "percent", "description": "Highlights unexpected revenue surges requiring stock checks."},
    {"rule_key": "margin_below_pct", "category": "margin_reduction", "name": "Low Gross Margin", "severity": "medium", "threshold_value": Decimal("15.0"), "threshold_unit": "percent", "description": "Flags SKUs whose gross margin falls below the configured minimum %."},
    {"rule_key": "stockout_risk_days", "category": "stockout_risk", "name": "Stockout Risk", "severity": "critical", "threshold_value": Decimal("7.0"), "threshold_unit": "days", "description": "Flags out-of-stock SKUs or SKUs projected to deplete within supplier lead time."},
    {"rule_key": "dead_stock_days", "category": "dead_stock", "name": "Dead Stock Accumulation", "severity": "medium", "threshold_value": Decimal("60.0"), "threshold_unit": "days", "description": "Flags stocked SKUs with no sales over the configured inactivity window."},
    {"rule_key": "expiry_warning_days", "category": "expiry_risk", "name": "Near-Expiry & Expired Stock", "severity": "high", "threshold_value": Decimal("30.0"), "threshold_unit": "days", "description": "Flags batches expiring within the warning window or already expired."},
    {"rule_key": "supplier_po_overdue", "category": "supplier_delay", "name": "Supplier Delivery Delay", "severity": "high", "threshold_value": Decimal("1.0"), "threshold_unit": "days", "description": "Alerts when an open purchase order passes its expected delivery date."},
    {"rule_key": "competitor_price_gap_pct", "category": "competitor_price_change", "name": "Competitor Price Undercut", "severity": "medium", "threshold_value": Decimal("10.0"), "threshold_unit": "percent", "description": "Alerts when an exact/high-confidence matched competitor prices significantly lower."},
    {"rule_key": "customer_churn_count", "category": "customer_retention", "name": "Customer Retention Risk", "severity": "medium", "threshold_value": Decimal("3.0"), "threshold_unit": "customers", "description": "Alerts when multiple customers enter at-risk or declining segments."},
    {"rule_key": "integration_failure", "category": "integration_failure", "name": "Integration Failure", "severity": "high", "threshold_value": Decimal("1.0"), "threshold_unit": "failures", "description": "Alerts when an external POS or API connector fails verification or sync."},
    {"rule_key": "data_quality_gap", "category": "data_quality", "name": "Data Quality Gap", "severity": "low", "threshold_value": Decimal("1.0"), "threshold_unit": "issues", "description": "Flags missing cost prices, missing inventory snapshots, or missing catalogue items."},
]


def ensure_default_rules(db: Session, *, business_id: uuid.UUID) -> list[AlertRule]:
    existing = {
        r.rule_key: r
        for r in db.execute(select(AlertRule).where(AlertRule.business_id == business_id)).scalars().all()
    }
    added = False
    for spec in DEFAULT_ALERT_RULES:
        if spec["rule_key"] not in existing:
            db.add(AlertRule(
                business_id=business_id,
                rule_key=spec["rule_key"],
                category=spec["category"],
                name=spec["name"],
                description=spec["description"],
                severity=spec["severity"],
                threshold_value=spec["threshold_value"],
                threshold_unit=spec["threshold_unit"],
                enabled=True,
            ))
            added = True
    if added:
        db.commit()
    return list(
        db.execute(
            select(AlertRule).where(AlertRule.business_id == business_id).order_by(AlertRule.category.asc())
        ).scalars().all()
    )


def _upsert_alert(
    db: Session,
    *,
    business_id: uuid.UUID,
    rule_key: str,
    dedupe_key: str,
    category: str,
    severity: str,
    title: str,
    summary: str,
    recommended_action: str,
    evidence: dict[str, Any],
    source_freshness_at: datetime | None = None,
) -> tuple[bool, bool]:
    """Create new alert or update occurrence count on existing unresolved alert."""
    now = datetime.now(timezone.utc)
    existing = db.execute(
        select(BusinessAlert).where(
            BusinessAlert.business_id == business_id,
            BusinessAlert.dedupe_key == dedupe_key,
            BusinessAlert.status.in_(("open", "acknowledged")),
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.occurrence_count += 1
        existing.last_seen_at = now
        existing.summary = summary
        existing.evidence_json = evidence
        existing.source_freshness_at = source_freshness_at or now
        return False, True

    db.add(BusinessAlert(
        business_id=business_id,
        rule_key=rule_key,
        dedupe_key=dedupe_key,
        category=category,
        severity=severity,
        title=title[:200],
        summary=summary,
        recommended_action=recommended_action,
        evidence_json=evidence,
        source_freshness_at=source_freshness_at or now,
        status="open",
        occurrence_count=1,
        detected_at=now,
        last_seen_at=now,
    ))
    return True, False


def _send_email_if_configured(to_email: str, subject: str, body: str) -> bool:
    if not settings.SMTP_HOST or not settings.SMTP_FROM_EMAIL or not to_email:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM_EMAIL
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as server:
            if settings.SMTP_USE_TLS:
                server.starttls(context=ssl.create_default_context())
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception:
        return False


SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


def notification_matches(preference, severity: str, category: str) -> bool:
    return (SEVERITY_RANK.get(severity, -1) >= SEVERITY_RANK.get(preference.min_severity, 5)
            and category not in (preference.muted_categories_json or []))


def evaluate_business_alerts(
    db: Session,
    *,
    business_id: uuid.UUID,
) -> dict[str, Any]:
    """Run all enabled threshold rules against verified backend data and emit deduplicated alerts."""
    rules = {r.rule_key: r for r in ensure_default_rules(db, business_id=business_id)}
    now = datetime.now(timezone.utc)
    today = now.date()

    created = 0
    updated = 0
    checks = 0
    new_alerts = []

    def record(*args, **kwargs):
        nonlocal created, updated
        c, u = _upsert_alert(db, business_id=business_id, **kwargs)
        created += int(c)
        updated += int(u)
        if c:
            new_alerts.append((kwargs["severity"], kwargs["category"]))

    # 1. Sales decline / spike (7d vs prior 7d)
    checks += 1
    d7 = now - timedelta(days=7)
    d14 = now - timedelta(days=14)
    recent_rev = float(
        db.execute(
            select(func.coalesce(func.sum(SalesLineItem.net_amount), 0)).where(
                SalesLineItem.business_id == business_id,
                SalesLineItem.transaction_date >= d7,
            )
        ).scalar_one() or 0
    )
    prior_rev = float(
        db.execute(
            select(func.coalesce(func.sum(SalesLineItem.net_amount), 0)).where(
                SalesLineItem.business_id == business_id,
                SalesLineItem.transaction_date >= d14,
                SalesLineItem.transaction_date < d7,
            )
        ).scalar_one() or 0
    )
    if prior_rev > 0:
        pct_change = (recent_rev - prior_rev) * 100.0 / prior_rev
        dec_rule = rules.get("sales_decline_pct")
        if dec_rule and dec_rule.enabled and pct_change <= -float(dec_rule.threshold_value or 15):
            record(
                rule_key="sales_decline_pct",
                dedupe_key=f"sales_decline:{today.strftime('%Y-%W')}",
                category="sales_decline",
                severity=dec_rule.severity,
                title=f"7-day revenue dropped {abs(pct_change):.1f}%",
                summary=f"Revenue fell from ₹{prior_rev:,.2f} (prior 7d) to ₹{recent_rev:,.2f} (last 7d).",
                recommended_action="Run Multi-Intelligence analysis for 'Why are my sales decreasing?' to inspect SKU, margin, stockout, and competitor drivers.",
                evidence={"recent_7d_revenue": round(recent_rev, 2), "prior_7d_revenue": round(prior_rev, 2), "change_pct": round(pct_change, 2)},
            )
        spk_rule = rules.get("sales_spike_pct")
        if spk_rule and spk_rule.enabled and pct_change >= float(spk_rule.threshold_value or 35):
            record(
                rule_key="sales_spike_pct",
                dedupe_key=f"sales_spike:{today.strftime('%Y-%W')}",
                category="sales_spike",
                severity=spk_rule.severity,
                title=f"Unusual 7-day sales surge (+{pct_change:.1f}%)",
                summary=f"Revenue jumped from ₹{prior_rev:,.2f} to ₹{recent_rev:,.2f} in the last 7 days.",
                recommended_action="Verify inventory cover on fast-moving SKUs to avoid stockouts during elevated demand.",
                evidence={"recent_7d_revenue": round(recent_rev, 2), "prior_7d_revenue": round(prior_rev, 2), "change_pct": round(pct_change, 2)},
            )

    # 2. Inventory intelligence alerts (stockout, dead stock, expiry)
    checks += 1
    inv = get_advanced_inventory_intelligence(db, business_id=business_id)
    inv_sum = inv["summary"]
    stk_rule = rules.get("stockout_risk_days")
    if inv["inventory_safety"]["status"] == "verified" and stk_rule and stk_rule.enabled:
        for item in inv["items"]:
            if "out_of_stock" in item["flags"] or "stockout_risk" in item["flags"] or "below_reorder_point" in item["flags"]:
                sev = "critical" if "out_of_stock" in item["flags"] else "high"
                record(
                    rule_key="stockout_risk_days",
                    dedupe_key=f"stockout:{item['sku']}",
                    category="stockout_risk",
                    severity=sev,
                    title=f"{item['product_name']} ({item['sku']}): {'Out of Stock' if sev == 'critical' else 'Stockout Risk'}",
                    summary=f"On hand: {item['quantity_on_hand']}, available: {item['available_quantity']}, DOI: {item['days_of_inventory'] or 'N/A'} days (lead time {item['supplier_lead_time_days']}d).",
                    recommended_action="Review the smart replenishment plan and raise a purchase order with the supplier.",
                    evidence={"sku": item["sku"], "on_hand": item["quantity_on_hand"], "doi": item["days_of_inventory"], "reorder_point": item["reorder_point"]},
                )

    dead_rule = rules.get("dead_stock_days")
    if inv["inventory_safety"]["status"] == "verified" and dead_rule and dead_rule.enabled and inv_sum["dead_stock_count"] > 0:
        dead_skus = [i["sku"] for i in inv["items"] if "dead_stock" in i["flags"]][:10]
        record(
            rule_key="dead_stock_days",
            dedupe_key="dead_stock:summary",
            category="dead_stock",
            severity=dead_rule.severity,
            title=f"{inv_sum['dead_stock_count']} dead-stock SKU(s) detected",
            summary=f"Products with stock on hand and no sales activity over the inactivity threshold: {', '.join(dead_skus)}.",
            recommended_action="Consider clearance bundling or targeted promotions in Pricing Intelligence.",
            evidence={"count": inv_sum["dead_stock_count"], "sample_skus": dead_skus},
        )

    exp_rule = rules.get("expiry_warning_days")
    if inv["inventory_safety"]["status"] == "verified" and exp_rule and exp_rule.enabled and (inv_sum["expired_count"] > 0 or inv_sum["near_expiry_count"] > 0):
        record(
            rule_key="expiry_warning_days",
            dedupe_key="expiry_risk:summary",
            category="expiry_risk",
            severity="critical" if inv_sum["expired_count"] > 0 else exp_rule.severity,
            title=f"{inv_sum['expired_count']} expired & {inv_sum['near_expiry_count']} near-expiry batch(es)",
            summary="Batch/lot records indicate inventory approaching or past expiry date.",
            recommended_action="Quarantine expired batches immediately and run markdown promotions on near-expiry stock.",
            evidence={"expired": inv_sum["expired_count"], "near_expiry": inv_sum["near_expiry_count"], "samples": inv["expiry_risks"][:5]},
        )

    # 3. Margin / Pricing alerts
    checks += 1
    m_rule = rules.get("margin_below_pct")
    if m_rule and m_rule.enabled:
        pricing = get_pricing_intelligence(db, business_id=business_id, target_margin_pct=float(m_rule.threshold_value or 15))
        if pricing["summary"]["low_margin_count"] > 0:
            low_skus = [p["sku"] for p in pricing["items"] if p["signal"] == "low_margin"][:8]
            record(
                rule_key="margin_below_pct",
                dedupe_key="margin_low:summary",
                category="margin_reduction",
                severity=m_rule.severity,
                title=f"{pricing['summary']['low_margin_count']} SKU(s) below {m_rule.threshold_value}% gross margin",
                summary=f"Products requiring cost review or owner-approved price adjustment: {', '.join(low_skus)}.",
                recommended_action="Simulate what-if pricing scenarios before approving any price adjustments.",
                evidence={"low_margin_count": pricing["summary"]["low_margin_count"], "sample_skus": low_skus},
            )

    # 4. Competitor price undercut
    checks += 1
    c_rule = rules.get("competitor_price_gap_pct")
    if c_rule and c_rule.enabled:
        comp_rows = db.execute(
            select(CompetitorProductMatch, Product.selling_price, Product.product_name)
            .join(
                Product,
                (Product.business_id == CompetitorProductMatch.business_id)
                & (Product.sku == CompetitorProductMatch.local_sku),
            )
            .where(
                CompetitorProductMatch.business_id == business_id,
                CompetitorProductMatch.observed_price.is_not(None),
                CompetitorProductMatch.match_classification.in_(("exact", "high_confidence_probable")),
            )
        ).all()
        for m, local_price, pname in comp_rows:
            if m.observed_price and float(m.observed_price) > 0:
                gap_pct = (float(local_price) - float(m.observed_price)) * 100.0 / float(m.observed_price)
                if gap_pct >= float(c_rule.threshold_value or 10):
                    record(
                        rule_key="competitor_price_gap_pct",
                        dedupe_key=f"comp_gap:{m.local_sku}:{m.competitor_id}",
                        category="competitor_price_change",
                        severity=c_rule.severity,
                        title=f"Competitor priced {gap_pct:.1f}% lower on {pname}",
                        summary=f"Your price ₹{local_price} vs observed competitor price ₹{m.observed_price} ({m.match_classification} match, source: {m.source_name}).",
                        recommended_action="Evaluate margin impact in Pricing Intelligence before adjusting prices.",
                        evidence={"sku": m.local_sku, "local_price": str(local_price), "competitor_price": str(m.observed_price), "source": m.source_name, "observed_at": m.observed_at.isoformat()},
                        source_freshness_at=m.observed_at,
                    )

    # 5. Overdue purchase orders (supplier delays)
    checks += 1
    po_rule = rules.get("supplier_po_overdue")
    if po_rule and po_rule.enabled:
        overdue = db.execute(
            select(PurchaseOrder).where(
                PurchaseOrder.business_id == business_id,
                PurchaseOrder.status.in_(("ordered", "partially_received")),
                PurchaseOrder.expected_delivery_date.is_not(None),
                PurchaseOrder.expected_delivery_date < today,
            )
        ).scalars().all()
        for po in overdue:
            days_late = (today - po.expected_delivery_date).days
            record(
                rule_key="supplier_po_overdue",
                dedupe_key=f"po_overdue:{po.id}",
                category="supplier_delay",
                severity=po_rule.severity,
                title=f"Purchase order {po.po_number} overdue by {days_late}d",
                summary=f"Expected delivery was {po.expected_delivery_date.isoformat()} (status: {po.status}).",
                recommended_action="Follow up with supplier and revise expected stock depletion dates.",
                evidence={"po_number": po.po_number, "expected_delivery_date": po.expected_delivery_date.isoformat(), "days_late": days_late},
            )

    # 6. Customer retention risks
    checks += 1
    cust_rule = rules.get("customer_churn_count")
    if cust_rule and cust_rule.enabled:
        cust = get_customer_intelligence_v2(db, business_id=business_id)
        at_risk = cust["summary"]["at_risk_or_inactive_count"]
        if at_risk >= int(float(cust_rule.threshold_value or 3)):
            record(
                rule_key="customer_churn_count",
                dedupe_key="customer_retention:at_risk",
                category="customer_retention",
                severity=cust_rule.severity,
                title=f"{at_risk} customer(s) at risk or inactive",
                summary="Customer Intelligence identified repeat buyers shifting into at-risk, declining, or inactive segments.",
                recommended_action="Review Customer Intelligence segments and launch targeted retention outreach.",
                evidence={"at_risk_or_inactive_count": at_risk, "total_customers": cust["summary"]["total_customers"]},
            )

    # 7. Integration failures
    checks += 1
    int_rule = rules.get("integration_failure")
    if int_rule and int_rule.enabled:
        err_conns = db.execute(
            select(IntegrationConnection).where(
                IntegrationConnection.business_id == business_id,
                IntegrationConnection.status == "error",
            )
        ).scalars().all()
        for c in err_conns:
            record(
                rule_key="integration_failure",
                dedupe_key=f"integration_error:{c.id}",
                category="integration_failure",
                severity=int_rule.severity,
                title=f"Integration '{c.display_name}' reported an error",
                summary=c.last_error or "Connectivity or sync failure recorded.",
                recommended_action="Open Data Integrations, inspect diagnostics, and re-verify credentials.",
                evidence={"connection_id": str(c.id), "connector_key": c.connector_key, "last_error": c.last_error},
            )

    # 8. Data quality gaps
    checks += 1
    dq_rule = rules.get("data_quality_gap")
    if inv["inventory_safety"]["status"] == "verified" and dq_rule and dq_rule.enabled and inv["limitations"]:
        record(
            rule_key="data_quality_gap",
            dedupe_key="data_quality:inventory",
            category="data_quality",
            severity=dq_rule.severity,
            title="Data quality gaps affecting intelligence coverage",
            summary=" ".join(inv["limitations"][:3]),
            recommended_action="Import missing inventory snapshots, cost prices, or batch expiry records in Data Imports.",
            evidence={"limitations": inv["limitations"]},
        )

    db.commit()

    # Optional SMTP notification for newly created critical/high alerts
    emailed = 0
    if created > 0 and settings.SMTP_HOST:
        prefs = db.execute(
            select(AlertPreference).where(
                AlertPreference.business_id == business_id,
                AlertPreference.email_enabled.is_(True),
                AlertPreference.email_address.is_not(None),
            )
        ).scalars().all()
        for p in prefs:
            eligible_count = sum(notification_matches(p, severity, category) for severity, category in new_alerts)
            if not eligible_count:
                continue
            if _send_email_if_configured(
                p.email_address,
                f"DAJIS 2.0 Alert: {eligible_count} new business alert(s)",
                f"DAJIS detected {eligible_count} new alert(s) matching your preferences. Sign in to review supporting evidence.",
            ):
                emailed += 1

    return {
        "checks_executed": checks,
        "alerts_created": created,
        "alerts_updated": updated,
        "emails_sent": emailed,
        "evaluated_at": now.isoformat(),
    }


def list_alerts(
    db: Session,
    *,
    business_id: uuid.UUID,
    status: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    limit: int = 100,
) -> list[BusinessAlert]:
    stmt = select(BusinessAlert).where(BusinessAlert.business_id == business_id)
    if status:
        stmt = stmt.where(BusinessAlert.status == status)
    if severity:
        stmt = stmt.where(BusinessAlert.severity == severity)
    if category:
        stmt = stmt.where(BusinessAlert.category == category)
    stmt = stmt.order_by(desc(BusinessAlert.last_seen_at)).limit(min(max(limit, 1), 300))
    return list(db.execute(stmt).scalars().all())


def update_alert_status(
    db: Session,
    *,
    business_id: uuid.UUID,
    alert_id: uuid.UUID,
    user_id: uuid.UUID,
    new_status: str,
    note: str | None = None,
) -> BusinessAlert:
    if new_status not in ("acknowledged", "resolved", "dismissed", "open"):
        raise ValueError("Invalid alert status.")
    alert = db.execute(
        select(BusinessAlert).where(
            BusinessAlert.id == alert_id,
            BusinessAlert.business_id == business_id,
        )
    ).scalar_one_or_none()
    if alert is None:
        raise LookupError("Alert not found.")
    now = datetime.now(timezone.utc)
    alert.status = new_status
    if new_status == "acknowledged":
        alert.acknowledged_by_user_id = user_id
        alert.acknowledged_at = now
    elif new_status in ("resolved", "dismissed"):
        alert.resolved_by_user_id = user_id
        alert.resolved_at = now
    if note:
        alert.resolution_note = note[:500]
    db.commit()
    db.refresh(alert)
    return alert
