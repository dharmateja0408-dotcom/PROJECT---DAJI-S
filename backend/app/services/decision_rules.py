import json
from datetime import date, datetime, timedelta
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from app.schemas.decision_rules import DecisionRecommendationsDraftRead
from app.services.predictive_readiness import INVENTORY_FRESHNESS_DAYS


RULE_ENGINE_VERSION = "0.1.0"

_PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    return None


def _as_int(value):
    try:
        return max(int(value or 0), 0)
    except (TypeError, ValueError):
        return 0


def _as_decimal(value):
    try:
        from decimal import Decimal
        return Decimal(str(value))
    except (TypeError, ValueError, ArithmeticError):
        return None


def _recommendation_id(
    business_id, rule_id, subject="business", evidence=None
):
    """Return a stable ID for one evidence occurrence."""
    fields = ("source", "metric", "observed_value", "scope")
    if rule_id in {"INV-001", "INV-002"}:
        # A new inventory snapshot is a new current-stock occurrence. For
        # rolling-window aggregate rules, omit period_end to avoid creating
        # a duplicate recommendation on every dashboard refresh.
        fields = (*fields, "observed_on")
    payload = [
        {
            key: str(entry.get(key)) if entry.get(key) is not None else None
            for key in fields
        }
        for entry in (evidence or [])
    ]
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    fingerprint = sha256(canonical.encode("utf-8")).hexdigest()[:24]
    stable_name = f"dajis:{business_id}:{rule_id}:{subject}:{fingerprint}"
    return f"{rule_id}:{uuid5(NAMESPACE_URL, stable_name)}"


def _evidence(
    source,
    metric,
    observed_value,
    scope,
    *,
    observed_on=None,
    note=None,
):
    return {
        "source": source,
        "metric": metric,
        "observed_value": str(observed_value)[:300],
        "scope": scope,
        "observed_on": observed_on,
        "note": note,
    }


def _recommendation(
    *,
    business_id,
    rule_id,
    subject,
    category,
    priority,
    title,
    summary,
    action,
    evidence,
    products=None,
    limitations=None,
):
    return {
        "recommendation_id": _recommendation_id(
            business_id, rule_id, subject, evidence
        ),
        "rule_id": rule_id,
        "category": category,
        "priority": priority,
        "title": title,
        "summary": summary,
        "recommended_action": action,
        "evidence": evidence,
        "affected_products": products or [],
        "limitations": limitations or [],
    }


def generate_decision_recommendations(context: dict) -> dict:
    """
    Apply deterministic, evidence-backed business decision rules.

    This function is pure: it does not access the database, call an LLM,
    mutate the supplied context, or perform business actions.
    """
    generated_at = context["generated_at"]
    if not isinstance(generated_at, datetime) or generated_at.tzinfo is None:
        raise ValueError("generated_at must be a timezone-aware datetime.")

    period = context["period"]
    zone = ZoneInfo(period["timezone"])
    business_today = generated_at.astimezone(zone).date()
    period_start = _as_date(period["start_date"])
    period_end = _as_date(period["end_date"])

    if period_start is None or period_end is None:
        raise ValueError("Decision period dates are required.")

    if period_start > period_end:
        raise ValueError("Decision period start must not exceed its end.")

    business_id = context["business_id"]
    recommendations = []

    inventory = context["inventory"]
    readiness = context["predictive"]["readiness"]
    inventory_cutoff = business_today - timedelta(
        days=INVENTORY_FRESHNESS_DAYS
    )

    # INV-001 and INV-002: only current, fresh, non-future snapshots.
    for product in inventory.get("products", []):
        snapshot_date = _as_date(product.get("snapshot_date"))
        quantity = _as_decimal(product.get("quantity_on_hand"))
        reorder_level = _as_decimal(product.get("reorder_level"))

        if snapshot_date is None or quantity is None:
            continue

        is_fresh = inventory_cutoff <= snapshot_date <= business_today
        if not is_fresh:
            continue

        sku = str(product.get("sku", "")).strip()
        name = str(product.get("product_name", sku)).strip()
        if not sku:
            continue

        affected_product = {
            "sku": sku,
            "product_name": name,
            "snapshot_date": snapshot_date,
            "quantity_on_hand": quantity,
            "reorder_level": reorder_level,
            "full_stockout_days": None,
        }

        if (
            product.get("stock_status") == "out_of_stock"
            and quantity == 0
        ):
            recommendations.append(
                _recommendation(
                    business_id=business_id,
                    rule_id="INV-001",
                    subject=sku,
                    category="inventory",
                    priority="high",
                    title=f"Verify out-of-stock status: {name}",
                    summary=(
                        f"The latest fresh inventory snapshot records "
                        f"zero units for {name}."
                    ),
                    action=(
                        "Verify physical shelf and backroom stock, check "
                        "recent receiving records, and decide whether "
                        "replenishment is required."
                    ),
                    evidence=[
                        _evidence(
                            "inventory",
                            "quantity_on_hand",
                            quantity,
                            "current_snapshot",
                            observed_on=snapshot_date,
                            note=(
                                f"Snapshot freshness threshold: "
                                f"{INVENTORY_FRESHNESS_DAYS} days."
                            ),
                        )
                    ],
                    products=[affected_product],
                    limitations=[
                        "An inventory snapshot is not a live stock feed. "
                        "Verify physical stock before making customer "
                        "commitments.",
                        "No purchase quantity or financial impact is "
                        "calculated.",
                    ],
                )
            )

        elif (
            product.get("stock_status") == "low_stock"
            and quantity > 0
            and reorder_level is not None
            and quantity <= reorder_level
        ):
            recommendations.append(
                _recommendation(
                    business_id=business_id,
                    rule_id="INV-002",
                    subject=sku,
                    category="inventory",
                    priority="medium",
                    title=f"Review low-stock item: {name}",
                    summary=(
                        f"{name} has {quantity} units, at or below its "
                        f"configured reorder level of {reorder_level}."
                    ),
                    action=(
                        "Review current demand, supplier lead time, and "
                        "available stock before deciding whether to "
                        "replenish this product."
                    ),
                    evidence=[
                        _evidence(
                            "inventory",
                            "quantity_on_hand",
                            quantity,
                            "current_snapshot",
                            observed_on=snapshot_date,
                        ),
                        _evidence(
                            "inventory",
                            "reorder_level",
                            reorder_level,
                            "current_snapshot",
                            observed_on=snapshot_date,
                        ),
                    ],
                    products=[affected_product],
                    limitations=[
                        "Reorder levels are configured planning inputs. "
                        "No purchase quantity or supplier order is "
                        "calculated.",
                    ],
                )
            )

    # INV-003: aggregate stale inventory evidence. Do not guess product IDs.
    stale_count = _as_int(
        readiness.get("stale_inventory_product_count")
    )
    if inventory.get("inventory_safety", {}).get("status") != "unverified" and stale_count:
        recommendations.append(
            _recommendation(
                business_id=business_id,
                rule_id="INV-003",
                subject="business",
                category="inventory",
                priority="medium",
                title="Refresh stale inventory records",
                summary=(
                    f"{stale_count} products have inventory snapshots "
                    f"older than {INVENTORY_FRESHNESS_DAYS} days."
                ),
                action=(
                    "Import a current inventory snapshot and verify that "
                    "the product catalogue is represented."
                ),
                evidence=[
                    _evidence(
                        "predictive_readiness",
                        "stale_inventory_product_count",
                        stale_count,
                        "as_of_generated_at",
                        observed_on=business_today,
                        note=(
                            f"DAJIS freshness threshold is "
                            f"{INVENTORY_FRESHNESS_DAYS} days."
                        ),
                    )
                ],
                limitations=[
                    "The readiness service supplies an aggregate count; "
                    "this rule does not infer which unlisted SKUs are stale.",
                ],
            )
        )

    # INV-004: missing snapshots are unknown stock, not zero stock.
    missing_count = _as_int(inventory.get("products_without_snapshot"))
    if missing_count:
        recommendations.append(
            _recommendation(
                business_id=business_id,
                rule_id="INV-004",
                subject="business",
                category="inventory",
                priority="medium",
                title="Complete missing inventory records",
                summary=(
                    f"{missing_count} catalogue products have no inventory "
                    "snapshot. Their current stock is unknown."
                ),
                action=(
                    "Record or import current stock quantities for the "
                    "missing catalogue products."
                ),
                evidence=[
                    _evidence(
                        "inventory",
                        "products_without_snapshot",
                        missing_count,
                        "as_of_generated_at",
                        observed_on=business_today,
                    )
                ],
                limitations=[
                    "Current stock is unknown because inventory records are missing. Missing inventory records do not prove that products "
                    "are out of stock.",
                ],
            )
        )

    # AVL-001: only complete observations can establish full stockout days.
    availability = context["availability"]
    availability_quality = (
        context["data_quality"]["availability"]["status"]
    )
    if availability_quality not in {
        "unknown", "unavailable", "no_data", "no_catalogue"
    }:
        truncated = _as_int(availability.get("products_truncated"))

        for product in availability.get("products", []):
            full_days = _as_int(product.get("full_stockout_days"))
            complete_days = _as_int(
                product.get("complete_observation_days")
            )

            if full_days <= 0 or full_days > complete_days:
                continue

            sku = str(product.get("sku", "")).strip()
            name = str(product.get("product_name", sku)).strip()
            if not sku:
                continue

            limitations = [
                "This is historical availability evidence for the "
                "selected period, not a current stock assessment."
            ]
            if truncated:
                limitations.append(
                    f"The availability product list is truncated by "
                    f"{truncated} products; only returned product rows "
                    "were evaluated."
                )

            recommendations.append(
                _recommendation(
                    business_id=business_id,
                    rule_id="AVL-001",
                    subject=sku,
                    category="availability",
                    priority="medium",
                    title=f"Review historical stockouts: {name}",
                    summary=(
                        f"{name} has {full_days} confirmed full-stockout "
                        f"days in the selected period."
                    ),
                    action=(
                        "Review the dates and operational causes of these "
                        "recorded stockouts, including replenishment and "
                        "supply interruptions."
                    ),
                    evidence=[
                        _evidence(
                            "availability",
                            "full_stockout_days",
                            (
                                f"{full_days} confirmed full-stockout days "
                                f"across {complete_days} complete observation "
                                "days"
                            ),
                            "decision_period",
                            observed_on=period_end,
                        )
                    ],
                    products=[
                        {
                            "sku": sku,
                            "product_name": name,
                            "full_stockout_days": full_days,
                        }
                    ],
                    limitations=limitations,
                )
            )

    # SAL-001: incomplete declared coverage.
    sales = context["sales"]
    coverage = readiness["sales_coverage"]
    if not coverage["is_complete"]:
        missing_ranges = coverage.get("missing_ranges", [])
        timezone_mismatches = _as_int(
            coverage.get("timezone_mismatch_count")
        )
        active_declarations = _as_int(
            coverage.get("active_declaration_count")
        )

        coverage_value = (
            f"incomplete; missing_ranges={len(missing_ranges)}; "
            f"timezone_mismatches={timezone_mismatches}; "
            f"active_declarations={active_declarations}"
        )

        recommendations.append(
            _recommendation(
                business_id=business_id,
                rule_id="SAL-001",
                subject="business",
                category="sales",
                priority="medium",
                title="Verify sales data coverage",
                summary=(
                    "Active sales coverage declarations do not cover the "
                    "entire selected decision period."
                ),
                action=(
                    "Review the missing date ranges and timezone alignment. "
                    "Confirm the POS export and submit corrected coverage "
                    "declarations where appropriate."
                ),
                evidence=[
                    _evidence(
                        "sales",
                        "sales_coverage.is_complete",
                        coverage_value,
                        "decision_period",
                        observed_on=period_end,
                        note=(
                            "Coverage is owner/manager declared and is not "
                            "independent proof of POS completeness."
                        ),
                    )
                ],
                limitations=[
                    "Sales comparisons and forecasts may be incomplete "
                    "when the requested period is not fully covered.",
                    "A coverage declaration does not independently verify "
                    "the source POS system.",
                ],
            )
        )

    # SAL-002: complete declaration but no transactions.
    elif _as_int(sales.get("transaction_count")) == 0:
        recommendations.append(
            _recommendation(
                business_id=business_id,
                rule_id="SAL-002",
                subject="business",
                category="sales",
                priority="medium",
                title="Verify zero recorded sales",
                summary=(
                    "Sales coverage is declared complete, but no "
                    "transactions were recorded in the selected period."
                ),
                action=(
                    "Check whether the store was closed, confirm the POS "
                    "export, and verify that the imported sales data is "
                    "correct."
                ),
                evidence=[
                    _evidence(
                        "sales",
                        "transaction_count",
                        0,
                        "decision_period",
                        observed_on=period_end,
                    )
                ],
                limitations=[
                    "Zero recorded transactions do not establish why "
                    "no sales were recorded.",
                ],
            )
        )

    # CUS-001: negative aspects from persisted, current analyses only.
    sentiment = context["sentiment"]
    analyzed_reviews = _as_int(sentiment.get("analyzed_reviews"))
    pending_reviews = _as_int(sentiment.get("pending_reviews"))

    if analyzed_reviews > 0:
        for aspect in sentiment.get("aspect_summary", []):
            negative_count = _as_int(aspect.get("negative_count"))
            mention_count = _as_int(aspect.get("mention_count"))

            if negative_count <= 0 or mention_count <= 0:
                continue

            aspect_name = str(aspect.get("aspect", "")).strip()
            if not aspect_name:
                continue

            limitations = [
                "This is a machine-classified signal from persisted "
                "sentiment analyses, not proof of a customer-wide problem.",
                "Sentiment scope is all available history, not only the "
                "selected decision period.",
            ]
            if pending_reviews:
                limitations.append(
                    f"{pending_reviews} reviews are pending or require "
                    "re-analysis."
                )

            recommendations.append(
                _recommendation(
                    business_id=business_id,
                    rule_id="CUS-001",
                    subject=aspect_name.casefold(),
                    category="customer_feedback",
                    priority="low",
                    title=f"Review negative feedback about {aspect_name}",
                    summary=(
                        f"{negative_count} negative sentiment classifications "
                        f"were recorded across {mention_count} mentions of "
                        f"{aspect_name}."
                    ),
                    action=(
                        "Review the underlying feedback, validate the theme "
                        "and context, and decide whether an operational "
                        "follow-up is appropriate."
                    ),
                    evidence=[
                        _evidence(
                            "sentiment",
                            f"aspect.{aspect_name}.negative_count",
                            (
                                f"{negative_count} negative classifications "
                                f"out of {mention_count} mentions"
                            ),
                            "all_available_history",
                        )
                    ],
                    limitations=limitations,
                )
            )

    # MKT-001: descriptive price-position alert, never an instruction to reprice.
    market = context.get("market", {})
    for opportunity in market.get("product_opportunities", []):
        if opportunity.get("signal") != "local_price_above_competitor_median":
            continue
        sku = str(opportunity.get("local_sku", "")).strip()
        name = str(opportunity.get("product_name", sku)).strip()
        competitor_count = _as_int(opportunity.get("comparable_competitor_count"))
        local_price = _as_decimal(opportunity.get("local_selling_price"))
        median_price = _as_decimal(opportunity.get("median_competitor_price"))
        difference_percent = _as_decimal(opportunity.get("local_minus_median_percent"))
        if (
            not sku or not name or competitor_count < 2
            or local_price is None or median_price is None or median_price <= 0
            or difference_percent is None or local_price <= median_price
        ):
            continue
        observed_value = (
            f"{difference_percent}% above competitor median across "
            f"{competitor_count} competitors"
        )
        recommendations.append(
            _recommendation(
                business_id=business_id,
                rule_id="MKT-001",
                subject=sku,
                category="market",
                priority="low",
                title=f"Review competitor price position: {name}",
                summary=(
                    f"The current catalogue price for {name} is "
                    f"{difference_percent}% above the median of "
                    f"{competitor_count} competitors' latest fresh, "
                    "compatible verified prices."
                ),
                action=(
                    "Review the underlying observations alongside product cost, "
                    "gross margin, stock and customer response before making "
                    "any pricing decision."
                ),
                evidence=[
                    _evidence(
                        "market",
                        "local_price_vs_competitor_median",
                        observed_value,
                        "as_of_generated_at",
                        note=(
                            f"Local catalogue price: INR {local_price}; median competitor price: "
                            f"INR {median_price}; unit: {opportunity.get('price_unit')}."
                        ),
                    )
                ],
                products=[{"sku": sku, "product_name": name}],
                limitations=[
                    "This is a descriptive comparison, not a pricing recommendation.",
                    "The comparison excludes stale, unverified, rejected, non-INR and unit-incompatible observations.",
                    "It does not account for cost, margin, demand elasticity, promotions outside recorded observations, or customer behaviour.",
                ],
            )
        )

    recommendations.sort(
        key=lambda item: (
            _PRIORITY_ORDER[item["priority"]],
            item["rule_id"],
            item["title"].casefold(),
            item["recommendation_id"],
        )
    )

    result = {
        "business_id": business_id,
        "business_name": context["business_name"],
        "generated_at": generated_at,
        "decision_period_start": period_start,
        "decision_period_end": period_end,
        "rule_engine_version": RULE_ENGINE_VERSION,
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
    }

    return DecisionRecommendationsDraftRead.model_validate(
        result
    ).model_dump(mode="python")
