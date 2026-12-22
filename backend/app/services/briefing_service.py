"""Upgrade 10 — Intelligent Owner Briefing Generator.

Produces a contextual daily business briefing grounded purely in verified
database records, including previous day's sales, profit where cost data exists,
top/underperforming products, inventory risks, customer trends, competitor updates,
forecast shifts, alerts, opportunities, actions, pending decisions, and delta
since the previous briefing.
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Business,
    BusinessAlert,
    CompetitorCandidate,
    OwnerBriefing,
    PricingScenario,
    Product,
    SalesLineItem,
)
from app.services.advanced_forecasting import get_advanced_forecast_report
from app.services.reporting_window import completed_day_window
from app.services.customer_intelligence_v2 import get_customer_intelligence_v2
from app.services.inventory_safety import INVENTORY_ALERT_CATEGORIES
from app.services.inventory_intelligence_v2 import get_advanced_inventory_intelligence
from app.services.pricing_intelligence import get_pricing_intelligence


def generate_owner_briefing(
    db: Session,
    *,
    business_id: uuid.UUID,
    store_id: uuid.UUID | None = None,
    generated_by: str = "system",
) -> OwnerBriefing:
    business = db.get(Business, business_id)
    if business is None:
        raise LookupError("Business not found.")

    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo(business.timezone)).date()
    yesterday = today - timedelta(days=1)
    start_7d, period_end = completed_day_window(business.timezone, 7, now)
    start_30d, _ = completed_day_window(business.timezone, 30, now)

    # Previous briefing for "since last visit" delta
    prev_briefing = db.execute(
        select(OwnerBriefing)
        .where(OwnerBriefing.business_id == business_id)
        .order_by(desc(OwnerBriefing.generated_at))
        .limit(1)
    ).scalar_one_or_none()

    # Sales metrics (yesterday + trailing 7 days)
    y_start, y_end = completed_day_window(business.timezone, 1, now)
    y_sales = db.execute(
        select(
            func.coalesce(func.sum(SalesLineItem.net_amount), 0).label("rev"),
            func.count(func.distinct(SalesLineItem.transaction_id)).label("tx"),
            func.coalesce(func.sum(SalesLineItem.quantity), 0).label("units"),
        ).where(
            SalesLineItem.business_id == business_id,
            SalesLineItem.transaction_date >= y_start,
            SalesLineItem.transaction_date < y_end,
        )
    ).one()

    w_sales = db.execute(
        select(
            func.coalesce(func.sum(SalesLineItem.net_amount), 0).label("rev"),
            func.count(func.distinct(SalesLineItem.transaction_id)).label("tx"),
            func.coalesce(func.sum(SalesLineItem.quantity), 0).label("units"),
        ).where(
            SalesLineItem.business_id == business_id,
            SalesLineItem.transaction_date >= start_7d,
            SalesLineItem.transaction_date < period_end,
        )
    ).one()

    # Top & underperforming products (30d)
    p_rows = db.execute(
        select(
            SalesLineItem.sku,
            Product.product_name,
            func.sum(SalesLineItem.net_amount).label("rev"),
            func.sum(SalesLineItem.quantity).label("units"),
        )
        .join(Product, (Product.business_id == SalesLineItem.business_id) & (Product.sku == SalesLineItem.sku))
        .where(
            SalesLineItem.business_id == business_id,
            SalesLineItem.transaction_date >= start_30d,
            SalesLineItem.transaction_date < period_end,
        )
        .group_by(SalesLineItem.sku, Product.product_name)
        .order_by(desc(func.sum(SalesLineItem.net_amount)))
    ).all()
    top_products = [{"sku": r.sku, "name": r.product_name, "revenue": str(round(float(r.rev), 2)), "units": str(r.units)} for r in p_rows[:5]]
    underperforming = [{"sku": r.sku, "name": r.product_name, "revenue": str(round(float(r.rev), 2)), "units": str(r.units)} for r in p_rows[-5:]] if len(p_rows) > 5 else []

    inv = get_advanced_inventory_intelligence(db, business_id=business_id)
    pricing = get_pricing_intelligence(db, business_id=business_id)
    customer = get_customer_intelligence_v2(db, business_id=business_id)
    forecast = get_advanced_forecast_report(db, business_id=business_id, business_timezone=business.timezone, horizon_days=7)

    total_open_alert_count = int(
        db.execute(
            select(func.count(BusinessAlert.id)).where(
                BusinessAlert.business_id == business_id,
                BusinessAlert.status == "open",
                BusinessAlert.category.not_in(INVENTORY_ALERT_CATEGORIES),
            )
        ).scalar_one() or 0
    )
    pending_pricing = int(
        db.execute(
            select(func.count(PricingScenario.id)).where(
                PricingScenario.business_id == business_id,
                PricingScenario.status == "draft",
            )
        ).scalar_one() or 0
    )
    pending_competitors = int(
        db.execute(
            select(func.count(CompetitorCandidate.id)).where(
                CompetitorCandidate.business_id == business_id,
                CompetitorCandidate.verification_status.in_(("discovered", "verified")),
            )
        ).scalar_one() or 0
    )

    y_rev = float(y_sales.rev or 0)
    w_rev = float(w_sales.rev or 0)
    headline = (
        f"Yesterday: ₹{y_rev:,.2f} ({int(y_sales.tx or 0)} orders) · "
        "Inventory unverified · "
        f"{total_open_alert_count} open alert(s)"
    )

    highlights = [
        f"Last 7 days revenue: ₹{w_rev:,.2f} across {int(w_sales.tx or 0)} transactions.",
        inv["inventory_safety"]["reason"],
    ]
    if pricing["summary"]["blended_gross_margin_pct"] is not None:
        highlights.append(f"Blended gross margin (cost-covered sales): {pricing['summary']['blended_gross_margin_pct']}%.")
    if forecast["status"] == "ok":
        highlights.append(
            f"7-day forecast ({forecast['selected_model']}): ₹{forecast['total_predicted']:,.2f} ({forecast['confidence_quality']} confidence)."
        )

    risks = []
    if inv["inventory_safety"]["status"] == "verified" and inv["summary"]["out_of_stock_count"] > 0:
        risks.append({"area": "inventory", "severity": "critical", "text": f"{inv['summary']['out_of_stock_count']} SKU(s) out of stock."})
    if inv["inventory_safety"]["status"] == "verified" and inv["summary"]["stockout_risk_count"] > 0:
        risks.append({"area": "inventory", "severity": "high", "text": f"{inv['summary']['stockout_risk_count']} SKU(s) at stockout risk within lead time."})
    if inv["inventory_safety"]["status"] == "verified" and (inv["summary"]["expired_count"] > 0 or inv["summary"]["near_expiry_count"] > 0):
        risks.append({"area": "expiry", "severity": "high", "text": f"{inv['summary']['expired_count']} expired, {inv['summary']['near_expiry_count']} near-expiry batch(es)."})
    if customer["summary"]["at_risk_or_inactive_count"] > 0:
        risks.append({"area": "customers", "severity": "medium", "text": f"{customer['summary']['at_risk_or_inactive_count']} customer(s) at risk or inactive."})

    opportunities = []
    for opp in pricing["opportunities"][:5]:
        opportunities.append({"area": "pricing", "sku": opp["sku"], "text": f"{opp['product_name']}: {opp['reason']}"})
    if customer["market_basket"]["pairs"]:
        top_pair = customer["market_basket"]["pairs"][0]
        opportunities.append({
            "area": "merchandising",
            "text": f"Bundle opportunity: {top_pair['product_a']} + {top_pair['product_b']} (lift {top_pair['lift']}x).",
        })

    recommended_actions = []
    if inv["replenishment_plan"]:
        recommended_actions.append({
            "priority": "high",
            "action": f"Review replenishment plan for {len(inv['replenishment_plan'])} SKU(s) (est. ₹{float(inv['summary']['recommended_replenishment_cost']):,.2f}).",
        })
    if total_open_alert_count:
        recommended_actions.append({
            "priority": "high",
            "action": f"Triage {total_open_alert_count} open smart alert(s) in Notifications & Alerts.",
        })
    if pending_competitors:
        recommended_actions.append({
            "priority": "medium",
            "action": f"Review and approve/reject {pending_competitors} discovered competitor candidate(s).",
        })

    pending_decisions = []
    if pending_pricing:
        pending_decisions.append({"type": "pricing_scenario", "count": pending_pricing, "label": f"{pending_pricing} pricing scenario(s) awaiting owner approval"})
    if pending_competitors:
        pending_decisions.append({"type": "competitor_candidate", "count": pending_competitors, "label": f"{pending_competitors} competitor candidate(s) awaiting review"})

    since_last = {
        "previous_briefing_at": prev_briefing.generated_at.isoformat() if prev_briefing else None,
        "new_alerts_since": db.scalar(select(func.count(BusinessAlert.id)).where(
            BusinessAlert.business_id == business_id,
            BusinessAlert.category.not_in(INVENTORY_ALERT_CATEGORIES),
            BusinessAlert.detected_at > prev_briefing.generated_at,
            BusinessAlert.detected_at <= now,
        )) or 0 if prev_briefing else None,
        "revenue_7d_delta": (
            round(w_rev - float(prev_briefing.summary_json.get("revenue_7d", w_rev)), 2)
            if prev_briefing and prev_briefing.summary_json
            else None
        ),
    }

    briefing = OwnerBriefing(
        business_id=business_id,
        store_id=store_id,
        briefing_date=today,
        period_start=yesterday,
        period_end=yesterday,
        headline=headline[:260],
        summary_json={
            "reporting_windows": {
                "timezone": business.timezone,
                "yesterday": {"start": y_start.isoformat(), "end_exclusive": y_end.isoformat()},
                "revenue_7d": {"start": start_7d.isoformat(), "end_exclusive": period_end.isoformat()},
                "products_30d": {"start": start_30d.isoformat(), "end_exclusive": period_end.isoformat()},
            },
            "yesterday_revenue": str(round(y_rev, 2)),
            "yesterday_transactions": int(y_sales.tx or 0),
            "yesterday_units": str(y_sales.units or 0),
            "revenue_7d": str(round(w_rev, 2)),
            "transactions_7d": int(w_sales.tx or 0),
            "gross_margin_pct": pricing["summary"]["blended_gross_margin_pct"],
            "inventory_value": inv["summary"]["total_inventory_value"],
            "open_alert_count": total_open_alert_count,
            "top_products": top_products,
            "underperforming_products": underperforming,
            "forecast_summary": {
                "status": forecast["status"],
                "selected_model": forecast.get("selected_model"),
                "total_predicted_7d": forecast.get("total_predicted"),
                "confidence": forecast.get("confidence_quality"),
            },
        },
        highlights_json=highlights,
        risks_json=risks,
        opportunities_json=opportunities,
        recommended_actions_json=recommended_actions,
        pending_decisions_json=pending_decisions,
        since_last_visit_json=since_last,
        data_quality_json={
            "inventory_quality": inv["data_quality"],
            "forecast_quality": forecast.get("confidence_quality", "insufficient_data"),
            "customer_quality": customer["data_quality"],
            "limitations": list(set(inv["limitations"][:2] + forecast.get("limitations", [])[:2])),
        },
        generated_by=generated_by[:80],
    )
    db.add(briefing)
    db.commit()
    db.refresh(briefing)
    return briefing


def list_owner_briefings(db: Session, *, business_id: uuid.UUID, limit: int = 14) -> list[OwnerBriefing]:
    return list(
        db.execute(
            select(OwnerBriefing)
            .where(OwnerBriefing.business_id == business_id)
            .order_by(desc(OwnerBriefing.generated_at))
            .limit(min(max(limit, 1), 60))
        ).scalars().all()
    )
