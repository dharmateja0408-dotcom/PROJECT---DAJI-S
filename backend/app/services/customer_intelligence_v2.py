"""Upgrade 5 — Customer Intelligence 2.0.

Implements RFM segmentation (8 named segments), retention & cohort analysis,
transparent churn-risk estimation, Customer Lifetime Value (CLV) estimation,
AOV, repeat-purchase behavior, market-basket / product affinity analysis
(support, confidence, lift), and customer profitability where cost data exists.
Protects sensitive customer PII by exposing only masked identifiers.
"""

import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CustomerRecord, CustomerTransaction, Product, SalesLineItem

SEGMENTS = (
    "high_value",
    "loyal",
    "frequent_buyer",
    "potential_repeat",
    "new",
    "at_risk",
    "declining",
    "inactive",
)


def _q2(val: float | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _quantile_score(value: float, sorted_vals: list[float], reverse: bool = False) -> int:
    if not sorted_vals:
        return 3
    n = len(sorted_vals)
    pos = sum(1 for v in sorted_vals if v <= value)
    pct = pos / n
    score = 5 if pct >= 0.8 else 4 if pct >= 0.6 else 3 if pct >= 0.4 else 2 if pct >= 0.2 else 1
    return (6 - score) if reverse else score


def _classify_segment(r: int, f: int, m: int, recency_days: int, freq: int) -> str:
    if freq == 1 and recency_days <= 30:
        return "new"
    if recency_days > 120:
        return "inactive"
    if r >= 4 and m >= 4 and f >= 3:
        return "high_value"
    if f >= 4 and r >= 3:
        return "loyal"
    if f >= 4 and r <= 2:
        return "at_risk"
    if r <= 2 and m >= 3:
        return "declining"
    if f >= 3:
        return "frequent_buyer"
    if freq >= 2 or recency_days <= 60:
        return "potential_repeat"
    return "at_risk"


def get_market_basket_analysis(
    db: Session,
    *,
    business_id: uuid.UUID,
    min_support: float = 0.02,
    limit: int = 20,
) -> dict:
    """Compute product affinity pairs (support, confidence, lift) from real sales transactions."""
    rows = db.execute(
        select(SalesLineItem.transaction_id, SalesLineItem.sku)
        .where(SalesLineItem.business_id == business_id)
    ).all()

    baskets: dict[str, set[str]] = defaultdict(set)
    for tx_id, sku in rows:
        baskets[tx_id].add(sku)

    total_baskets = len(baskets)
    if total_baskets == 0:
        return {"total_transactions": 0, "multi_item_transactions": 0, "pairs": []}

    product_names = {
        p.sku: p.product_name
        for p in db.execute(select(Product).where(Product.business_id == business_id)).scalars().all()
    }

    sku_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    multi_item = 0

    for items in baskets.values():
        if len(items) >= 2:
            multi_item += 1
        for s in items:
            sku_counts[s] += 1
        for pair in combinations(sorted(items), 2):
            pair_counts[pair] += 1

    pairs = []
    for (a, b), count in pair_counts.most_common(200):
        support = count / total_baskets
        if support < min_support and count < 2:
            continue
        conf_a_to_b = count / sku_counts[a] if sku_counts[a] else 0
        conf_b_to_a = count / sku_counts[b] if sku_counts[b] else 0
        expected = (sku_counts[a] / total_baskets) * (sku_counts[b] / total_baskets)
        lift = support / expected if expected > 0 else 0
        pairs.append({
            "sku_a": a,
            "product_a": product_names.get(a, a),
            "sku_b": b,
            "product_b": product_names.get(b, b),
            "co_occurrence_count": count,
            "support": round(support, 4),
            "confidence_a_to_b": round(conf_a_to_b, 4),
            "confidence_b_to_a": round(conf_b_to_a, 4),
            "lift": round(lift, 3),
        })

    pairs.sort(key=lambda x: (x["lift"], x["co_occurrence_count"]), reverse=True)
    return {
        "total_transactions": total_baskets,
        "multi_item_transactions": multi_item,
        "pairs": pairs[:limit],
    }


def get_customer_intelligence_v2(
    db: Session,
    *,
    business_id: uuid.UUID,
    include_pii_masked: bool = True,
) -> dict:
    """Comprehensive RFM, retention, cohort, churn, CLV, profitability, and market-basket report."""
    now = datetime.now(timezone.utc)
    records = db.execute(
        select(CustomerRecord).where(CustomerRecord.business_id == business_id)
    ).scalars().all()
    txs = db.execute(
        select(CustomerTransaction).where(
            CustomerTransaction.business_id == business_id,
            CustomerTransaction.is_return.is_(False),
        )
    ).scalars().all()

    basket = get_market_basket_analysis(db, business_id=business_id)

    if not records or not txs:
        return {
            "data_quality": "no_customer_transactions",
            "methodology": _methodology_summary(),
            "summary": {
                "total_customers": len(records),
                "active_customers": 0,
                "repeat_customers": 0,
                "repeat_purchase_rate_pct": 0.0,
                "average_order_value": "0.00",
                "total_revenue": "0.00",
                "average_clv_estimate": "0.00",
                "at_risk_or_inactive_count": 0,
                "profitability_available": False,
            },
            "segments": {s: {"count": 0, "revenue": "0.00", "avg_clv": "0.00"} for s in SEGMENTS},
            "customers": [],
            "cohorts": [],
            "market_basket": basket,
            "limitations": [
                "No customer-linked transactions are recorded yet. Import customer IDs with transactions or connect a POS integration to unlock RFM, cohort, churn, and CLV analytics.",
            ],
        }

    tx_by_customer: dict[uuid.UUID, list[CustomerTransaction]] = defaultdict(list)
    for tx in txs:
        tx_by_customer[tx.customer_id].append(tx)

    recency_list: list[float] = []
    freq_list: list[float] = []
    monetary_list: list[float] = []
    raw_metrics: list[dict] = []

    for rec in records:
        ctxs = tx_by_customer.get(rec.id, [])
        if not ctxs:
            continue
        last_dt = max(t.transaction_date for t in ctxs)
        first_dt = min(t.transaction_date for t in ctxs)
        recency_days = max(0, (now - last_dt).days)
        freq = len(ctxs)
        monetary = float(sum(t.net_amount for t in ctxs))
        cost_vals = [float(t.estimated_cost) for t in ctxs if t.estimated_cost is not None]
        has_all_cost = len(cost_vals) == len(ctxs)
        profit = (monetary - sum(cost_vals)) if has_all_cost else None

        recency_list.append(float(recency_days))
        freq_list.append(float(freq))
        monetary_list.append(monetary)

        raw_metrics.append({
            "record": rec,
            "recency_days": recency_days,
            "frequency": freq,
            "monetary": monetary,
            "aov": monetary / freq if freq else 0.0,
            "first_dt": first_dt,
            "last_dt": last_dt,
            "profit": profit,
        })

    rec_sorted = sorted(recency_list)
    freq_sorted = sorted(freq_list)
    mon_sorted = sorted(monetary_list)

    segment_buckets: dict[str, dict] = {s: {"count": 0, "revenue": 0.0, "clv_sum": 0.0} for s in SEGMENTS}
    customers_out: list[dict] = []
    total_rev = 0.0
    total_tx = 0
    repeat_count = 0
    clv_sum = 0.0
    profit_available_count = 0
    cohort_map: dict[str, dict[int, set[uuid.UUID]]] = defaultdict(lambda: defaultdict(set))

    for m in raw_metrics:
        rec = m["record"]
        r_score = _quantile_score(float(m["recency_days"]), rec_sorted, reverse=True)
        f_score = _quantile_score(float(m["frequency"]), freq_sorted, reverse=False)
        m_score = _quantile_score(float(m["monetary"]), mon_sorted, reverse=False)
        seg = _classify_segment(r_score, f_score, m_score, m["recency_days"], m["frequency"])

        # Heuristic churn probability (transparently documented)
        churn_risk = min(0.95, max(0.05, round((m["recency_days"] / 150.0) * 0.75 + (1.0 / (m["frequency"] + 1)) * 0.25, 2)))
        # Simple 12-month annualized CLV estimate discounted by retention (1 - churn_risk)
        active_months = max(1.0, ((m["last_dt"] - m["first_dt"]).days / 30.0) or 1.0)
        monthly_value = m["monetary"] / active_months
        retention_factor = max(0.15, 1.0 - churn_risk)
        clv_est = round(monthly_value * 12.0 * retention_factor, 2)

        segment_buckets[seg]["count"] += 1
        segment_buckets[seg]["revenue"] += m["monetary"]
        segment_buckets[seg]["clv_sum"] += clv_est

        total_rev += m["monetary"]
        total_tx += m["frequency"]
        if m["frequency"] >= 2:
            repeat_count += 1
        clv_sum += clv_est
        if m["profit"] is not None:
            profit_available_count += 1

        # Cohort tracking (acquisition month -> active month offset)
        acq_month = m["first_dt"].strftime("%Y-%m")
        for tx in tx_by_customer[rec.id]:
            offset = (tx.transaction_date.year - m["first_dt"].year) * 12 + (tx.transaction_date.month - m["first_dt"].month)
            if 0 <= offset <= 11:
                cohort_map[acq_month][offset].add(rec.id)

        customers_out.append({
            "customer_id": str(rec.id),
            "display_label": rec.display_label or f"Customer {rec.external_customer_id[-6:]}",
            "email_masked": rec.email_masked if include_pii_masked else None,
            "phone_masked": rec.phone_masked if include_pii_masked else None,
            "segment": seg,
            "recency_days": m["recency_days"],
            "frequency": m["frequency"],
            "monetary_value": str(_q2(m["monetary"])),
            "average_order_value": str(_q2(m["aov"])),
            "rfm_scores": {"r": r_score, "f": f_score, "m": m_score},
            "churn_risk_score": churn_risk,
            "churn_risk_label": "high" if churn_risk >= 0.65 else "medium" if churn_risk >= 0.35 else "low",
            "clv_estimate_12m": str(_q2(clv_est)),
            "estimated_profit": str(_q2(m["profit"])) if m["profit"] is not None else None,
            "last_purchase_at": m["last_dt"].isoformat(),
        })

    cohorts_out = []
    for acq_month in sorted(cohort_map.keys()):
        base_size = len(cohort_map[acq_month].get(0, set()))
        if base_size == 0:
            continue
        retention = {
            f"m{offset}": round(len(cohort_map[acq_month].get(offset, set())) * 100.0 / base_size, 1)
            for offset in range(0, 6)
            if offset in cohort_map[acq_month]
        }
        cohorts_out.append({"cohort_month": acq_month, "cohort_size": base_size, "retention_pct": retention})

    active_count = len(raw_metrics)
    limitations = []
    if profit_available_count < active_count:
        limitations.append(
            f"Customer profitability is only available for {profit_available_count}/{active_count} customers due to missing cost data."
        )
    limitations.append("CLV and churn risk are heuristic model estimates, not guaranteed future outcomes.")

    return {
        "data_quality": "complete" if active_count >= 10 else "limited_sample",
        "methodology": _methodology_summary(),
        "summary": {
            "total_customers": len(records),
            "active_customers": active_count,
            "repeat_customers": repeat_count,
            "repeat_purchase_rate_pct": round(repeat_count * 100.0 / active_count, 2) if active_count else 0.0,
            "average_order_value": str(_q2(total_rev / total_tx)) if total_tx else "0.00",
            "total_revenue": str(_q2(total_rev)),
            "average_clv_estimate": str(_q2(clv_sum / active_count)) if active_count else "0.00",
            "at_risk_or_inactive_count": segment_buckets["at_risk"]["count"] + segment_buckets["declining"]["count"] + segment_buckets["inactive"]["count"],
            "profitability_available": profit_available_count > 0,
        },
        "segments": {
            seg: {
                "count": data["count"],
                "revenue": str(_q2(data["revenue"])),
                "avg_clv": str(_q2(data["clv_sum"] / data["count"])) if data["count"] else "0.00",
            }
            for seg, data in segment_buckets.items()
        },
        "customers": sorted(customers_out, key=lambda c: float(c["monetary_value"]), reverse=True)[:100],
        "cohorts": cohorts_out,
        "market_basket": basket,
        "limitations": limitations,
    }


def _methodology_summary() -> dict:
    return {
        "rfm": "Quintile-based (1-5) scoring on Recency (lower days = higher score), Frequency (orders), and Monetary value.",
        "churn_risk": "Transparent heuristic: min(0.95, (recency_days/150)*0.75 + (1/(frequency+1))*0.25). Not a trained survival model.",
        "clv_12m": "Estimate: (observed_revenue / active_months) * 12 * max(0.15, 1 - churn_risk). Subject to sample period bias.",
        "market_basket": "Exact co-occurrence support, confidence, and lift across multi-item transaction IDs.",
    }
