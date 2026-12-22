from copy import deepcopy
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from app.schemas.decision_rules import DecisionRecommendationsRead
from app.services.predictive_readiness import INVENTORY_FRESHNESS_DAYS


PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

RULE_POLICY = {
    "INV-001": ("inventory", "high", "inventory"),
    "INV-002": ("inventory", "medium", "inventory"),
    "INV-003": ("inventory", "medium", "predictive_readiness"),
    "INV-004": ("inventory", "medium", "inventory"),
    "AVL-001": ("availability", "medium", "availability"),
    "SAL-001": ("sales", "medium", "sales"),
    "SAL-002": ("sales", "medium", "sales"),
    "CUS-001": ("customer_feedback", "low", "sentiment"),
    "MKT-001": ("market", "low", "market"),
}


def _date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def _decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _integer(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _evidence(
    item, source, metric, *, observed_value=None, scope=None, observed_on=None
):
    matches = [
        entry for entry in item.get("evidence", [])
        if entry.get("source") == source and entry.get("metric") == metric
    ]
    if len(matches) != 1:
        return False
    entry = matches[0]
    if observed_value is not None and str(entry.get("observed_value")) != str(observed_value):
        return False
    if scope is not None and entry.get("scope") != scope:
        return False
    if observed_on is not None and _date(entry.get("observed_on")) != _date(observed_on):
        return False
    return True

def _product(context, sku):
    matches = [
        product
        for product in context["inventory"].get("products", [])
        if product.get("sku") == sku
    ]
    return matches[0] if len(matches) == 1 else None


def _validate_inventory(context, item, rule_id):
    products = item.get("affected_products", [])
    expected_count = 1 if rule_id == "INV-001" else 2
    if len(products) != 1 or len(item.get("evidence", [])) != expected_count:
        return False
    supplied = products[0]
    source = _product(context, supplied.get("sku"))
    if source is None:
        return False

    snapshot_date = _date(source.get("snapshot_date"))
    quantity = _decimal(source.get("quantity_on_hand"))
    reorder = _decimal(source.get("reorder_level"))
    if snapshot_date is None or quantity is None:
        return False
    zone = ZoneInfo(context["period"]["timezone"])
    today = context["generated_at"].astimezone(zone).date()
    cutoff = today - timedelta(days=INVENTORY_FRESHNESS_DAYS)
    if not cutoff <= snapshot_date <= today:
        return False

    if (
        _date(supplied.get("snapshot_date")) != snapshot_date
        or _decimal(supplied.get("quantity_on_hand")) != quantity
        or _decimal(supplied.get("reorder_level")) != reorder
        or supplied.get("product_name") != source.get("product_name")
    ):
        return False

    if rule_id == "INV-001":
        return (
            source.get("stock_status") == "out_of_stock"
            and quantity == 0
            and _evidence(
                item, "inventory", "quantity_on_hand",
                observed_value=str(quantity), scope="current_snapshot",
                observed_on=snapshot_date,
            )
        )

    return (
        source.get("stock_status") == "low_stock"
        and quantity > 0 and reorder is not None and quantity <= reorder
        and _evidence(
            item, "inventory", "quantity_on_hand",
            observed_value=str(quantity), scope="current_snapshot",
            observed_on=snapshot_date,
        )
        and _evidence(
            item, "inventory", "reorder_level",
            observed_value=str(reorder), scope="current_snapshot",
            observed_on=snapshot_date,
        )
    )

def _validate_rule(context, item):
    rule_id = item.get("rule_id")
    policy = RULE_POLICY.get(rule_id)
    if policy is None:
        return False
    category, priority, required_source = policy
    if item.get("category") != category or item.get("priority") != priority:
        return False
    if not item.get("recommendation_id", "").startswith(f"{rule_id}:"):
        return False
    evidence = item.get("evidence", [])
    if not evidence or not any(entry.get("source") == required_source for entry in evidence):
        return False

    period_end = _date(context["period"]["end_date"])
    zone = ZoneInfo(context["period"]["timezone"])
    business_today = context["generated_at"].astimezone(zone).date()

    if rule_id in ("INV-001", "INV-002", "INV-003") and context["inventory"].get("inventory_safety", {}).get("status") == "unverified":
        return False
    if rule_id in ("INV-001", "INV-002"):
        return _validate_inventory(context, item, rule_id)

    if rule_id == "INV-003":
        count = _integer(context["predictive"]["readiness"].get("stale_inventory_product_count"))
        return count > 0 and len(evidence) == 1 and _evidence(
            item, "predictive_readiness", "stale_inventory_product_count",
            observed_value=str(count), scope="as_of_generated_at",
            observed_on=business_today,
        )

    if rule_id == "INV-004":
        count = _integer(context["inventory"].get("products_without_snapshot"))
        return count > 0 and len(evidence) == 1 and _evidence(
            item, "inventory", "products_without_snapshot",
            observed_value=str(count), scope="as_of_generated_at",
            observed_on=business_today,
        )

    if rule_id == "AVL-001":
        if context["data_quality"]["availability"]["status"] in {
            "unknown", "unavailable", "no_data", "no_catalogue"
        }:
            return False
        products = item.get("affected_products", [])
        if len(products) != 1 or len(evidence) != 1:
            return False
        supplied = products[0]
        matching = [
            row for row in context["availability"].get("products", [])
            if row.get("sku") == supplied.get("sku")
        ]
        if len(matching) != 1:
            return False
        source = matching[0]
        full_days = _integer(source.get("full_stockout_days"))
        complete_days = _integer(source.get("complete_observation_days"))
        if (
            full_days <= 0 or full_days > complete_days
            or _integer(supplied.get("full_stockout_days")) != full_days
            or supplied.get("product_name") != source.get("product_name")
        ):
            return False
        expected = (
            f"{full_days} confirmed full-stockout days across "
            f"{complete_days} complete observation days"
        )
        return _evidence(
            item, "availability", "full_stockout_days",
            observed_value=expected, scope="decision_period",
            observed_on=period_end,
        )

    if rule_id == "SAL-001":
        coverage = context["predictive"]["readiness"]["sales_coverage"]
        missing = len(coverage.get("missing_ranges", []))
        timezone_mismatches = _integer(coverage.get("timezone_mismatch_count"))
        active = _integer(coverage.get("active_declaration_count"))
        expected = (
            f"incomplete; missing_ranges={missing}; "
            f"timezone_mismatches={timezone_mismatches}; active_declarations={active}"
        )
        return (
            coverage.get("is_complete") is False and len(evidence) == 1
            and _evidence(
                item, "sales", "sales_coverage.is_complete",
                observed_value=expected, scope="decision_period",
                observed_on=period_end,
            )
        )

    if rule_id == "SAL-002":
        coverage = context["predictive"]["readiness"]["sales_coverage"]
        transactions = _integer(context["sales"].get("transaction_count"))
        return (
            coverage.get("is_complete") is True and transactions == 0
            and len(evidence) == 1
            and _evidence(
                item, "sales", "transaction_count", observed_value="0",
                scope="decision_period", observed_on=period_end,
            )
        )

    if rule_id == "MKT-001":
        products = item.get("affected_products", [])
        if len(products) != 1 or len(evidence) != 1:
            return False
        supplied = products[0]
        sku = supplied.get("sku")
        matches = [
            row for row in context.get("market", {}).get("product_opportunities", [])
            if row.get("local_sku") == sku
        ]
        if len(matches) != 1:
            return False
        source = matches[0]
        competitor_count = _integer(source.get("comparable_competitor_count"))
        local_price = _decimal(source.get("local_selling_price"))
        median_price = _decimal(source.get("median_competitor_price"))
        difference_percent = _decimal(source.get("local_minus_median_percent"))
        if (
            source.get("signal") != "local_price_above_competitor_median"
            or competitor_count < 2
            or local_price is None or median_price is None or median_price <= 0
            or difference_percent is None or local_price <= median_price
            or supplied.get("product_name") != source.get("product_name")
        ):
            return False
        expected_value = (
            f"{difference_percent}% above competitor median across "
            f"{competitor_count} competitors"
        )
        return _evidence(
            item, "market", "local_price_vs_competitor_median",
            observed_value=expected_value, scope="as_of_generated_at",
        )

    if rule_id == "CUS-001":
        sentiment = context["sentiment"]
        if (
            _integer(sentiment.get("analyzed_reviews")) <= 0
            or sentiment.get("analysis_scope") != "all_available_history"
            or len(evidence) != 1
        ):
            return False
        matching = [
            aspect for aspect in sentiment.get("aspect_summary", [])
            if evidence[0].get("metric") == f"aspect.{aspect.get('aspect')}.negative_count"
        ]
        if len(matching) != 1:
            return False
        negative = _integer(matching[0].get("negative_count"))
        mentions = _integer(matching[0].get("mention_count"))
        if negative <= 0 or mentions <= 0:
            return False
        expected = f"{negative} negative classifications out of {mentions} mentions"
        return _evidence(
            item, "sentiment", evidence[0].get("metric"),
            observed_value=expected, scope="all_available_history",
        )
    return False

def _deduplication_key(item):
    products = item.get("affected_products", [])
    if products:
        subject = tuple(
            sorted(product.get("sku", "") for product in products)
        )
    else:
        subject = tuple(
            sorted(
                entry.get("metric", "")
                for entry in item.get("evidence", [])
            )
        )

    return item.get("rule_id"), subject


def validate_and_prioritize_recommendations(
    context: dict,
    recommendations: dict,
) -> dict:
    """
    Revalidate M6.2 results against the original context.

    Invalid or stale claims are suppressed. Duplicate recommendations
    are removed. This service performs no database writes or LLM calls.
    """
    if recommendations["business_id"] != context["business_id"]:
        raise ValueError("Recommendation business does not match context.")

    if recommendations["generated_at"] != context["generated_at"]:
        raise ValueError("Recommendation timestamp does not match context.")

    input_items = recommendations.get("recommendations", [])
    validated = []
    suppressed_count = 0
    duplicate_count = 0
    seen = set()

    for original in input_items:
        item = deepcopy(original)

        if not _validate_rule(context, item):
            suppressed_count += 1
            continue

        key = _deduplication_key(item)
        if key in seen:
            duplicate_count += 1
            continue

        seen.add(key)
        validated.append(item)

    validated.sort(
        key=lambda item: (
            PRIORITY_ORDER[item["priority"]],
            item["rule_id"],
            item["title"].casefold(),
            item["recommendation_id"],
        )
    )

    warnings = []

    if context["inventory"].get("products_truncated"):
        warnings.append(
            "Inventory product details are truncated. Product-level "
            "rules were evaluated only against returned products."
        )

    if _integer(context["availability"].get("products_truncated")):
        warnings.append(
            "Availability product details are truncated. Historical "
            "stockout rules were evaluated only against returned products."
        )

    pending = _integer(context["sentiment"].get("pending_reviews"))
    if pending:
        warnings.append(
            f"{pending} reviews are pending or require sentiment re-analysis."
        )

    if context["data_quality"]["customer"]["status"] == "partial":
        warnings.append(
            "Customer feedback is an observed sample, not a census "
            "of the customer population."
        )

    if not input_items:
        validation_status = "no_recommendations"
    elif suppressed_count or duplicate_count:
        validation_status = "passed_with_suppressions"
    else:
        validation_status = "passed"

    result = deepcopy(recommendations)
    result["recommendations"] = validated
    result["recommendation_count"] = len(validated)
    result["validation"] = {
        "status": validation_status,
        "input_count": len(input_items),
        "validated_count": len(validated),
        "suppressed_count": suppressed_count,
        "duplicate_count": duplicate_count,
        "warnings": warnings,
    }

    return DecisionRecommendationsRead.model_validate(
        result
    ).model_dump(mode="python")
