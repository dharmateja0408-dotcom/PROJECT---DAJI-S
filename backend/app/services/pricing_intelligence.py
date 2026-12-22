"""Upgrade 11 — Smart Pricing Intelligence & What-If Scenario Engine.

Calculates gross margins, minimum price floors, discount/promotion impact,
competitor price gap comparisons, pricing opportunities, and explicit what-if
scenarios. Never claims empirical price elasticity without sufficient paired
observations, and never alters POS prices without explicit owner approval.
"""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Business,
    CompetitorProductMatch,
    MarketCompetitor,
    PricingHistory,
    PricingScenario,
    Product,
    SalesLineItem,
)
from app.services.audit import record_audit_event
from app.services.reporting_window import completed_day_window


ZERO = Decimal("0")


def _q2(val: Decimal | float | int) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def get_pricing_intelligence(
    db: Session,
    *,
    business_id: uuid.UUID,
    target_margin_pct: float = 20.0,
    lookback_days: int = 30,
) -> dict:
    """Analyze product margins, discounts, competitor price gaps, and pricing opportunities."""
    business = db.get(Business, business_id)
    cutoff, end = completed_day_window(business.timezone, lookback_days)
    products = db.execute(
        select(Product).where(Product.business_id == business_id).order_by(Product.sku.asc())
    ).scalars().all()

    sales_rows = db.execute(
        select(
            SalesLineItem.sku,
            func.sum(SalesLineItem.quantity).label("units"),
            func.sum(SalesLineItem.net_amount).label("revenue"),
            func.sum(SalesLineItem.discount_amount).label("discounts"),
        )
        .where(
            SalesLineItem.business_id == business_id,
            SalesLineItem.transaction_date >= cutoff,
            SalesLineItem.transaction_date < end,
        )
        .group_by(SalesLineItem.sku)
    ).all()
    sales_map = {r.sku: r for r in sales_rows}

    # Latest verified/exact competitor prices
    comp_rows = db.execute(
        select(CompetitorProductMatch, MarketCompetitor.name)
        .join(MarketCompetitor, CompetitorProductMatch.competitor_id == MarketCompetitor.id)
        .where(
            CompetitorProductMatch.business_id == business_id,
            CompetitorProductMatch.observed_price.is_not(None),
            CompetitorProductMatch.match_classification.in_(("exact", "high_confidence_probable")),
        )
        .order_by(desc(CompetitorProductMatch.observed_at))
    ).all()
    comp_prices: dict[str, list[dict]] = {}
    for match, comp_name in comp_rows:
        comp_prices.setdefault(match.local_sku, []).append({
            "competitor": comp_name,
            "price": float(match.observed_price),
            "classification": match.match_classification,
            "is_promotion": match.is_promotion,
            "observed_at": match.observed_at.isoformat(),
        })

    # Count price changes per SKU to assess elasticity observability
    hist_counts = dict(
        db.execute(
            select(PricingHistory.sku, func.count(PricingHistory.id))
            .where(PricingHistory.business_id == business_id)
            .group_by(PricingHistory.sku)
        ).all()
    )

    items = []
    opportunities = []
    low_margin_count = 0
    overpriced_count = 0
    underpriced_count = 0
    total_discounts = ZERO
    total_rev = ZERO
    total_gross_profit = ZERO
    cost_covered_rev = ZERO

    for prod in products:
        price = Decimal(prod.selling_price)
        cost = Decimal(prod.cost_price) if prod.cost_price is not None else None
        srow = sales_map.get(prod.sku)
        units = Decimal(srow.units or 0) if srow else ZERO
        rev = Decimal(srow.revenue or 0) if srow else ZERO
        disc = Decimal(srow.discounts or 0) if srow else ZERO

        total_rev += rev
        total_discounts += disc

        gross_margin_amount = (price - cost) if cost is not None else None
        gross_margin_pct = (
            float((price - cost) * Decimal("100") / price)
            if (cost is not None and price > 0)
            else None
        )
        min_price_floor = (
            _q2(cost / Decimal(str(max(0.01, 1.0 - target_margin_pct / 100.0))))
            if cost is not None
            else None
        )
        if cost is not None and units > 0:
            total_gross_profit += (rev - cost * units)
            cost_covered_rev += rev

        c_list = comp_prices.get(prod.sku, [])
        avg_comp_price = round(sum(c["price"] for c in c_list) / len(c_list), 2) if c_list else None
        price_gap_pct = (
            round((float(price) - avg_comp_price) * 100.0 / avg_comp_price, 2)
            if (avg_comp_price and avg_comp_price > 0)
            else None
        )
        is_above_market = price_gap_pct is not None and price_gap_pct > 10.0
        if is_above_market:
            overpriced_count += 1

        signal = "balanced"
        if gross_margin_pct is not None and gross_margin_pct < target_margin_pct:
            low_margin_count += 1
            signal = "low_margin"
            opportunities.append({
                "sku": prod.sku,
                "product_name": prod.product_name,
                "type": "margin_recovery",
                "reason": f"Gross margin ({gross_margin_pct:.1f}%) is below target ({target_margin_pct:.1f}%).",
                "suggested_floor_price": str(min_price_floor) if min_price_floor else None,
                "requires_owner_approval": True,
            })
        elif price_gap_pct is not None and price_gap_pct < -8.0:
            underpriced_count += 1
            signal = "below_market"
            opportunities.append({
                "sku": prod.sku,
                "product_name": prod.product_name,
                "type": "price_upside",
                "reason": f"Current price is {abs(price_gap_pct):.1f}% below matched competitor average (₹{avg_comp_price:.2f}).",
                "suggested_floor_price": str(min_price_floor) if min_price_floor else None,
                "requires_owner_approval": True,
            })
        elif price_gap_pct is not None and price_gap_pct > 10.0:
            signal = "above_market"
            opportunities.append({
                "sku": prod.sku,
                "product_name": prod.product_name,
                "type": "competitive_pressure",
                "reason": f"Current price is {price_gap_pct:.1f}% above matched competitor average (₹{avg_comp_price:.2f}).",
                "suggested_floor_price": str(min_price_floor) if min_price_floor else None,
                "requires_owner_approval": True,
            })

        discount_pct_of_rev = round(float(disc) * 100.0 / float(rev + disc), 2) if (rev + disc) > 0 else 0.0

        items.append({
            "sku": prod.sku,
            "product_name": prod.product_name,
            "category": prod.category,
            "selling_price": str(_q2(price)),
            "cost_price": str(_q2(cost)) if cost is not None else None,
            "gross_margin_amount": str(_q2(gross_margin_amount)) if gross_margin_amount is not None else None,
            "gross_margin_pct": round(gross_margin_pct, 2) if gross_margin_pct is not None else None,
            "minimum_price_floor": str(min_price_floor) if min_price_floor is not None else None,
            "units_sold_period": str(_q2(units)),
            "revenue_period": str(_q2(rev)),
            "discounts_period": str(_q2(disc)),
            "discount_rate_pct": discount_pct_of_rev,
            "competitor_avg_price": avg_comp_price,
            "competitor_price_gap_pct": price_gap_pct,
            "is_above_market": is_above_market,
            "competitor_match_count": len(c_list),
            "price_history_observations": int(hist_counts.get(prod.sku, 0)),
            "elasticity_measurable": int(hist_counts.get(prod.sku, 0)) >= 5,
            "signal": signal,
        })

    blended_margin = (
        round(float(total_gross_profit) * 100.0 / float(cost_covered_rev), 2)
        if cost_covered_rev > 0
        else None
    )

    limitations = [
        "Operating expenses are not tracked; net margin cannot be calculated without expense data.",
        "Price elasticity requires at least 5 historical price changes with volume observations.",
        "DAJIS never modifies live POS prices automatically; all price adjustments require owner approval.",
    ]
    if not comp_rows:
        limitations.append("No matched competitor observations available yet; run Competitor Discovery to populate price gaps.")

    return {
        "lookback_days": lookback_days,
        "target_margin_pct": target_margin_pct,
        "summary": {
            "sku_count": len(products),
            "low_margin_count": low_margin_count,
            "underpriced_vs_market_count": underpriced_count,
            "overpriced_vs_market_count": overpriced_count,
            "total_revenue_period": str(_q2(total_rev)),
            "total_discounts_period": str(_q2(total_discounts)),
            "total_gross_profit_covered": str(_q2(total_gross_profit)),
            "blended_gross_margin_pct": blended_margin,
        },
        "items": items,
        "opportunities": opportunities,
        "limitations": limitations,
    }


def simulate_pricing_scenario(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    sku: str,
    proposed_price: Decimal,
    name: str | None = None,
    assumed_elasticity: float = -1.2,
    horizon_days: int = 30,
    save: bool = True,
) -> dict:
    """Explicit what-if pricing scenario (e.g. +5% price change) with full methodology transparency."""
    product = db.execute(
        select(Product).where(Product.business_id == business_id, Product.sku == sku).with_for_update()
    ).scalar_one_or_none()
    if product is None:
        raise ValueError(f"Product SKU '{sku}' not found.")

    current_price = Decimal(product.selling_price)
    if current_price <= 0:
        raise ValueError("Current selling price must be positive to compute percentage change.")
    cost_price = Decimal(product.cost_price) if product.cost_price is not None else None

    business = db.get(Business, business_id)
    cutoff, end = completed_day_window(business.timezone, 30)
    units_30d = db.execute(
        select(func.coalesce(func.sum(SalesLineItem.quantity), 0)).where(
            SalesLineItem.business_id == business_id,
            SalesLineItem.sku == sku,
            SalesLineItem.transaction_date >= cutoff,
            SalesLineItem.transaction_date < end,
        )
    ).scalar_one()
    baseline_daily_units = float(units_30d or 0) / 30.0

    # Check if historical elasticity can be measured
    hist_count = int(
        db.execute(
            select(func.count(PricingHistory.id)).where(
                PricingHistory.business_id == business_id,
                PricingHistory.sku == sku,
            )
        ).scalar_one() or 0
    )
    elasticity_source = "user_assumption" if hist_count < 5 else "historical_review_recommended"

    price_delta_pct = float((proposed_price - current_price) * Decimal("100") / current_price)
    demand_delta_pct = max(-95.0, min(300.0, assumed_elasticity * price_delta_pct))

    new_daily_units = max(0.0, baseline_daily_units * (1.0 + demand_delta_pct / 100.0))
    base_rev = float(current_price) * baseline_daily_units * horizon_days
    new_rev = float(proposed_price) * new_daily_units * horizon_days
    rev_delta = new_rev - base_rev

    base_profit = (float(current_price - cost_price) * baseline_daily_units * horizon_days) if cost_price is not None else None
    new_profit = (float(proposed_price - cost_price) * new_daily_units * horizon_days) if cost_price is not None else None
    profit_delta = (new_profit - base_profit) if (new_profit is not None and base_profit is not None) else None

    assumptions = {
        "methodology": "constant_elasticity_linear_approximation",
        "formula": "demand_delta_pct = assumed_elasticity * price_delta_pct",
        "price_delta_pct": round(price_delta_pct, 2),
        "assumed_elasticity": assumed_elasticity,
        "elasticity_source": elasticity_source,
        "historical_price_changes_observed": hist_count,
        "horizon_days": horizon_days,
        "warning": (
            "Empirical elasticity is NOT statistically verified because fewer than 5 historical price changes exist. "
            "Treat demand/revenue/profit deltas strictly as illustrative assumption-based scenarios."
        ),
    }

    scenario_id = None
    reused = False
    if save:
        drafts = db.scalars(select(PricingScenario).where(
            PricingScenario.business_id == business_id, PricingScenario.sku == sku,
            PricingScenario.status == "draft",
            PricingScenario.proposed_price == _q2(proposed_price),
            PricingScenario.assumed_elasticity == Decimal(str(assumed_elasticity)),
        )).all()
        existing = next((draft for draft in drafts
                         if (draft.assumptions_json or {}).get("horizon_days") == horizon_days
                         and (not name or draft.name == name)), None)
        if existing:
            scenario_id = str(existing.id)
            reused = True
        else:
            scen = PricingScenario(
                business_id=business_id,
                sku=sku,
                name=name or f"{sku}: ₹{_q2(current_price)} → ₹{_q2(proposed_price)} ({price_delta_pct:+.1f}%)",
                current_price=_q2(current_price),
                proposed_price=_q2(proposed_price),
                cost_price=_q2(cost_price) if cost_price is not None else None,
                assumed_elasticity=Decimal(str(assumed_elasticity)),
                elasticity_source=elasticity_source,
                baseline_daily_units=Decimal(str(round(baseline_daily_units, 3))),
                estimated_demand_delta_pct=Decimal(str(round(demand_delta_pct, 2))),
                estimated_revenue_delta=_q2(rev_delta),
                estimated_profit_delta=_q2(profit_delta) if profit_delta is not None else None,
                assumptions_json=assumptions,
                requires_owner_approval=True,
                status="draft",
                created_by_user_id=user_id,
            )
            db.add(scen)
            db.commit()
            db.refresh(scen)
            scenario_id = str(scen.id)

    return {
        "scenario_id": scenario_id,
        "reused_existing_draft": reused,
        "sku": sku,
        "product_name": product.product_name,
        "current_price": str(_q2(current_price)),
        "proposed_price": str(_q2(proposed_price)),
        "cost_price": str(_q2(cost_price)) if cost_price is not None else None,
        "price_delta_pct": round(price_delta_pct, 2),
        "baseline_daily_units": round(baseline_daily_units, 3),
        "projected_daily_units": round(new_daily_units, 3),
        "estimated_demand_delta_pct": round(demand_delta_pct, 2),
        "horizon_days": horizon_days,
        "baseline_revenue": str(_q2(base_rev)),
        "projected_revenue": str(_q2(new_rev)),
        "estimated_revenue_delta": str(_q2(rev_delta)),
        "baseline_profit": str(_q2(base_profit)) if base_profit is not None else None,
        "projected_profit": str(_q2(new_profit)) if new_profit is not None else None,
        "estimated_profit_delta": str(_q2(profit_delta)) if profit_delta is not None else None,
        "requires_owner_approval": True,
        "status": "draft",
        "assumptions": assumptions,
    }


def list_pricing_scenarios(db: Session, *, business_id: uuid.UUID) -> list[PricingScenario]:
    return list(
        db.execute(
            select(PricingScenario)
            .where(PricingScenario.business_id == business_id)
            .order_by(desc(PricingScenario.created_at))
        ).scalars().all()
    )


def decide_pricing_scenario(
    db: Session,
    *,
    business_id: uuid.UUID,
    scenario_id: uuid.UUID,
    user_id: uuid.UUID,
    decision: str,
    note: str | None = None,
) -> PricingScenario:
    """Owner explicitly approves or rejects a pricing scenario (never auto-updates POS)."""
    if decision not in ("approved", "rejected", "archived"):
        raise ValueError("Decision must be 'approved', 'rejected', or 'archived'.")
    scen = db.execute(
        select(PricingScenario).where(
            PricingScenario.id == scenario_id,
            PricingScenario.business_id == business_id,
        )
    ).scalar_one_or_none()
    if scen is None:
        raise LookupError("Pricing scenario not found.")
    scen.status = decision
    scen.approved_by_user_id = user_id
    scen.approved_at = datetime.now(timezone.utc)
    if note:
        scen.notes = note
    record_audit_event(
        db,
        business_id=business_id,
        user_id=user_id,
        action=f"pricing.scenario_{decision}",
        resource_type="pricing_scenario",
        resource_id=str(scen.id),
        summary=f"Owner marked pricing scenario for {scen.sku} as {decision}.",
    )
    db.commit()
    db.refresh(scen)
    return scen
