"""Upgrade 9 — The 9 Independent Specialist Intelligence Modules.

Each specialist has a defined responsibility, service interface, inputs, outputs,
evidence references, permission scope, and graceful error handling.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Business, Product, SalesLineItem
from app.services.advanced_forecasting import get_advanced_forecast_report
from app.services.competitor_discovery import list_candidates, list_competitor_comparisons
from app.services.customer_intelligence_v2 import get_customer_intelligence_v2
from app.services.inventory_intelligence_v2 import get_advanced_inventory_intelligence
from app.services.pricing_intelligence import get_pricing_intelligence
from app.services.reporting_window import completed_day_window
from app.services.sales_analytics import get_sales_summary


@dataclass(frozen=True)
class SpecialistSpec:
    key: str
    name: str
    responsibility: str
    required_roles: tuple[str, ...]
    executor: Callable[[Session, uuid.UUID, Business, dict[str, Any]], dict[str, Any]]


def _run_sales(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    summary = get_sales_summary(db, business_id=business_id, business_timezone=business.timezone)
    d7, end = completed_day_window(business.timezone, 7, now)
    d14, _ = completed_day_window(business.timezone, 14, now)
    rev_7 = float(db.execute(select(func.coalesce(func.sum(SalesLineItem.net_amount), 0)).where(SalesLineItem.business_id == business_id, SalesLineItem.transaction_date >= d7, SalesLineItem.transaction_date < end)).scalar_one() or 0)
    rev_prev_7 = float(db.execute(select(func.coalesce(func.sum(SalesLineItem.net_amount), 0)).where(SalesLineItem.business_id == business_id, SalesLineItem.transaction_date >= d14, SalesLineItem.transaction_date < d7)).scalar_one() or 0)
    wow_pct = round((rev_7 - rev_prev_7) * 100.0 / rev_prev_7, 2) if rev_prev_7 > 0 else None
    top_names = [p["product_name"] for p in summary["top_products"][:3]]
    finding = f"Total recorded revenue: ₹{float(summary['total_revenue']):,.2f} across {summary['transaction_count']} transactions (AOV ₹{float(summary['average_order_value']):,.2f})."
    if wow_pct is not None:
        finding += f" Recent 7-day trend: {wow_pct:+.1f}% vs prior 7 days."
    return {
        "summary": finding,
        "metrics": {
            "total_revenue": str(summary["total_revenue"]),
            "transaction_count": summary["transaction_count"],
            "average_order_value": str(summary["average_order_value"]),
            "units_sold": str(summary["units_sold"]),
            "revenue_last_7d": round(rev_7, 2),
            "revenue_prior_7d": round(rev_prev_7, 2),
            "wow_change_pct": wow_pct,
            "top_products": top_names,
        },
        "evidence": [{"source": "sales_line_items", "transactions": summary["transaction_count"], "period_note": "all recorded history + trailing 14d WoW"}],
        "flags": ["sales_declining"] if (wow_pct is not None and wow_pct < -10) else (["sales_growing"] if (wow_pct is not None and wow_pct > 10) else []),
    }


def _run_inventory(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    inv = get_advanced_inventory_intelligence(db, business_id=business_id)
    s = inv["summary"]
    if inv["inventory_safety"]["status"] != "verified":
        return {
            "summary": inv["inventory_safety"]["reason"],
            "metrics": s, "replenishment_count": 0,
            "evidence": [{"source": "inventory_snapshots", "data_quality": "unverified"}],
            "limitations": inv["limitations"], "flags": [],
        }
    finding = (
        f"{s['tracked_sku_count']}/{s['catalogue_sku_count']} SKUs tracked (value ₹{float(s['total_inventory_value']):,.2f}). "
        f"Out of stock: {s['out_of_stock_count']}, stockout risk: {s['stockout_risk_count']}, "
        f"overstock: {s['overstock_count']}, dead stock: {s['dead_stock_count']}, expiry alerts: {s['near_expiry_count'] + s['expired_count']}."
    )
    flags = []
    if s["out_of_stock_count"] > 0 or s["stockout_risk_count"] > 0:
        flags.append("inventory_stockout_risk")
    if s["dead_stock_count"] > 0:
        flags.append("inventory_dead_stock")
    if s["expired_count"] > 0 or s["near_expiry_count"] > 0:
        flags.append("inventory_expiry_risk")
    return {
        "summary": finding,
        "metrics": s,
        "replenishment_count": len(inv["replenishment_plan"]),
        "evidence": [{"source": "inventory_snapshots+products+movements", "as_of_date": inv["as_of_date"], "data_quality": inv["data_quality"]}],
        "limitations": inv["limitations"],
        "flags": flags,
    }


def _run_predictive(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    fc = get_advanced_forecast_report(db, business_id=business_id, business_timezone=business.timezone, horizon_days=14)
    if fc["status"] != "ok":
        return {
            "summary": "Forecasting is blocked until the required sales coverage and history are available.",
            "metrics": {"status": "insufficient_data", "history_days": fc.get("history_days")},
            "evidence": [{"source": "sales_line_items", "status": "insufficient_data"}],
            "limitations": fc["limitations"],
            "flags": ["forecast_insufficient_data"],
        }
    return {
        "summary": (
            f"14-day revenue forecast ({fc['selected_model']}): ₹{fc['total_predicted']:,.2f} "
            f"(confidence: {fc['confidence_quality']}, WAPE: {fc['error_metrics'].get('wape_pct')}%)."
        ),
        "metrics": {
            "selected_model": fc["selected_model"],
            "total_predicted_14d": fc["total_predicted"],
            "confidence_quality": fc["confidence_quality"],
            "error_metrics": fc["error_metrics"],
        },
        "evidence": [{"source": "advanced_forecasting", "historical_period": fc["historical_period"], "model": fc["selected_model"]}],
        "limitations": fc["limitations"],
        "flags": ["forecast_ready"],
    }


def _run_customer(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    cust = get_customer_intelligence_v2(db, business_id=business_id)
    s = cust["summary"]
    if s["active_customers"] == 0:
        return {
            "summary": "No customer-linked transactions available yet for RFM/churn/CLV analysis.",
            "metrics": s,
            "evidence": [{"source": "customer_records+customer_transactions", "status": "no_data"}],
            "limitations": cust["limitations"],
            "flags": ["customer_data_missing"],
        }
    return {
        "summary": (
            f"{s['active_customers']} active customer(s), repeat rate {s['repeat_purchase_rate_pct']}%, "
            f"avg CLV estimate ₹{float(s['average_clv_estimate']):,.2f}, at-risk/inactive: {s['at_risk_or_inactive_count']}."
        ),
        "metrics": s,
        "top_basket_pairs": cust["market_basket"]["pairs"][:3],
        "evidence": [{"source": "customer_intelligence_v2", "data_quality": cust["data_quality"]}],
        "limitations": cust["limitations"],
        "flags": ["customer_churn_risk"] if s["at_risk_or_inactive_count"] > 0 else [],
    }


def _run_market(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    candidates = list_candidates(db, business_id=business_id)
    comparisons = list_competitor_comparisons(db, business_id=business_id)
    approved = sum(1 for c in candidates if c.verification_status == "approved")
    undercuts = [c for c in comparisons if c["price_difference_pct"] is not None and c["price_difference_pct"] > 5.0]
    finding = (
        f"{approved} approved competitor(s), {len(candidates)} total discovered candidate(s), "
        f"{len(comparisons)} matched product comparison(s) ({len(undercuts)} where local price is >5% higher)."
    )
    return {
        "summary": finding,
        "metrics": {
            "discovered_candidates": len(candidates),
            "approved_competitors": approved,
            "product_comparisons": len(comparisons),
            "competitor_undercuts": len(undercuts),
        },
        "evidence": [{"source": "competitor_candidates+competitor_product_matches", "observed_count": len(comparisons)}],
        "flags": ["competitor_price_pressure"] if undercuts else [],
    }


def _run_pricing(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    pr = get_pricing_intelligence(db, business_id=business_id)
    s = pr["summary"]
    finding = (
        f"Blended gross margin: {s['blended_gross_margin_pct']}% (cost-covered sales). "
        f"Low-margin SKUs: {s['low_margin_count']}, discounts given: ₹{float(s['total_discounts_period']):,.2f}, "
        f"above-market SKUs: {s['overpriced_vs_market_count']}."
    )
    flags = []
    if s["low_margin_count"] > 0:
        flags.append("low_margin_detected")
    if s["overpriced_vs_market_count"] > 0:
        flags.append("pricing_above_market")
    return {
        "summary": finding,
        "metrics": s,
        "opportunities_count": len(pr["opportunities"]),
        "evidence": [{"source": "pricing_intelligence", "lookback_days": pr["lookback_days"]}],
        "limitations": pr["limitations"],
        "flags": flags,
    }


def _run_financial(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    pr = get_pricing_intelligence(db, business_id=business_id)
    inv = get_advanced_inventory_intelligence(db, business_id=business_id)
    s = pr["summary"]
    isum = inv["summary"]
    finding = (
        f"Covered gross profit (30d): ₹{float(s['total_gross_profit_covered']):,.2f} on ₹{float(s['total_revenue_period']):,.2f} revenue. "
        f"Discounts: ₹{float(s['total_discounts_period']):,.2f}. Inventory valuation and wastage are unverified."
    )
    return {
        "summary": finding,
        "metrics": {
            "gross_profit_30d": s["total_gross_profit_covered"],
            "revenue_30d": s["total_revenue_period"],
            "blended_margin_pct": s["blended_gross_margin_pct"],
            "discounts_30d": s["total_discounts_period"],
            "wastage_value": isum["total_wastage_value"],
            "inventory_value": isum["total_inventory_value"],
        },
        "evidence": [{"source": "sales+products+inventory", "note": "Operating expenses excluded (not imported)"}],
        "limitations": ["Net profit requires operating expense data (rent, staff, utilities), which is not currently tracked."],
        "flags": [],
    }


def _run_data_quality(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    total_products = int(db.execute(select(func.count(Product.id)).where(Product.business_id == business_id)).scalar_one() or 0)
    missing_cost = int(db.execute(select(func.count(Product.id)).where(Product.business_id == business_id, Product.cost_price.is_(None))).scalar_one() or 0)
    total_sales = int(db.execute(select(func.count(SalesLineItem.id)).where(SalesLineItem.business_id == business_id)).scalar_one() or 0)
    issues = []
    if total_products == 0:
        issues.append("No products imported in catalogue.")
    if missing_cost > 0:
        issues.append(f"{missing_cost}/{total_products} products missing cost_price (limits margin/profit accuracy).")
    if total_sales == 0:
        issues.append("No sales line items recorded yet.")
    score = 100
    if total_products == 0:
        score -= 40
    elif missing_cost > 0:
        score -= min(30, int(missing_cost * 30 / total_products))
    if total_sales == 0:
        score -= 40
    return {
        "summary": f"Data quality score: {max(0, score)}/100 ({len(issues)} issue(s) detected).",
        "metrics": {"score": max(0, score), "total_products": total_products, "missing_cost_count": missing_cost, "sales_line_count": total_sales},
        "evidence": [{"source": "catalogue_and_sales_audit", "issues": issues}],
        "limitations": issues,
        "flags": ["data_quality_issues"] if issues else ["data_quality_strong"],
    }


def _run_advisory(db: Session, business_id: uuid.UUID, business: Business, context: dict[str, Any]) -> dict[str, Any]:
    """Synthesizes upstream specialist outputs into prioritized business actions."""
    upstream: dict[str, dict[str, Any]] = context.get("upstream_outputs", {})
    priorities: list[dict[str, str]] = []
    for key, out in upstream.items():
        for flag in out.get("flags", []):
            if flag == "inventory_stockout_risk":
                priorities.append({"priority": "critical", "module": key, "action": "Execute smart replenishment for at-risk/out-of-stock SKUs."})
            elif flag == "sales_declining":
                priorities.append({"priority": "high", "module": key, "action": "Audit declining SKUs alongside competitor prices and stockouts."})
            elif flag == "low_margin_detected":
                priorities.append({"priority": "high", "module": key, "action": "Review low-margin SKUs and run what-if pricing scenarios before owner approval."})
            elif flag == "competitor_price_pressure":
                priorities.append({"priority": "medium", "module": key, "action": "Compare matched competitor promotions and decide on selective price positioning."})
            elif flag == "customer_churn_risk":
                priorities.append({"priority": "medium", "module": key, "action": "Launch retention outreach for at-risk and declining customer segments."})
            elif flag == "data_quality_issues":
                priorities.append({"priority": "low", "module": key, "action": "Import missing cost prices, inventory snapshots, or sales history to strengthen insights."})

    if not priorities:
        priorities.append({"priority": "low", "module": "advisory", "action": "Continue monitoring daily briefings; no cross-module anomalies triggered."})
    priorities = list({(p["priority"], p["action"]): p for p in priorities}.values())
    priorities.sort(key=lambda p: {"critical": 0, "high": 1, "medium": 2, "low": 3}.get(p["priority"], 4))

    return {
        "summary": f"Synthesized {len(priorities)} prioritized action(s) from {len(upstream)} specialist module(s).",
        "metrics": {"actions_count": len(priorities), "specialists_synthesized": len(upstream)},
        "recommended_actions": priorities,
        "evidence": [{"source": "cross_module_synthesis", "upstream_modules": list(upstream.keys())}],
        "flags": [],
    }


SPECIALISTS: dict[str, SpecialistSpec] = {
    "sales": SpecialistSpec("sales", "Sales Intelligence", "Examines revenue, transaction volume, AOV, and WoW trends.", ("owner", "manager", "analyst", "viewer"), _run_sales),
    "inventory": SpecialistSpec("inventory", "Inventory Intelligence", "Inspects stockouts, overstock, dead stock, expiry, wastage, and replenishment.", ("owner", "manager", "analyst", "viewer"), _run_inventory),
    "predictive": SpecialistSpec("predictive", "Predictive Intelligence", "Runs multi-model forecasting, backtesting, and future demand risk checks.", ("owner", "manager", "analyst", "viewer"), _run_predictive),
    "customer": SpecialistSpec("customer", "Customer Intelligence", "Analyzes RFM segments, churn risk, CLV estimates, and basket affinity.", ("owner", "manager", "analyst"), _run_customer),
    "market": SpecialistSpec("market", "Market & Competitor Intelligence", "Reviews verified competitors, matched products, and observed price gaps.", ("owner", "manager", "analyst", "viewer"), _run_market),
    "pricing": SpecialistSpec("pricing", "Pricing Intelligence", "Evaluates gross margins, discounts, minimum floors, and price opportunities.", ("owner", "manager", "analyst"), _run_pricing),
    "financial": SpecialistSpec("financial", "Financial Intelligence", "Calculates covered gross profit, wastage losses, and working capital in stock.", ("owner", "manager"), _run_financial),
    "data_quality": SpecialistSpec("data_quality", "Data Quality Intelligence", "Audits completeness, missing costs, freshness, and source limitations.", ("owner", "manager", "analyst", "viewer"), _run_data_quality),
    "advisory": SpecialistSpec("advisory", "Business Advisory Intelligence", "Reconciles specialist findings into prioritized owner actions.", ("owner", "manager", "analyst", "viewer"), _run_advisory),
}


def list_specialists() -> list[dict[str, Any]]:
    return [
        {
            "key": sp.key,
            "name": sp.name,
            "responsibility": sp.responsibility,
            "required_roles": list(sp.required_roles),
        }
        for sp in SPECIALISTS.values()
    ]
