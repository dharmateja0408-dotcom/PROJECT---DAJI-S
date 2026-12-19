import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    CompetitorProductMapping,
    MarketCompetitor,
    MarketObservation,
    Product,
)


LOCAL_CATALOG_CURRENCY = "INR"
MONEY_QUANTUM = Decimal("0.01")
PERCENT_QUANTUM = Decimal("0.01")
MAX_ANALYZED_MAPPINGS = 2000
MAX_ANALYZED_OBSERVATIONS = 20000


def _normalized_unit(value: str) -> str:
    return " ".join(value.split()).casefold()


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _percent(value: Decimal) -> Decimal:
    return value.quantize(PERCENT_QUANTUM, rounding=ROUND_HALF_UP)


def _percentage(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator == 0:
        return Decimal("0.00")
    return _percent((numerator / denominator) * Decimal("100"))


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / Decimal("2")


def _is_comparable(observation: MarketObservation, product: Product) -> bool:
    return (
        observation.currency_code.upper() == LOCAL_CATALOG_CURRENCY
        and _normalized_unit(observation.price_unit) == _normalized_unit(product.unit)
    )


def get_market_advanced_insights(
    db: Session,
    *,
    business_id: uuid.UUID,
    window_days: int = 90,
    stale_after_days: int = 7,
    evaluated_at: datetime | None = None,
) -> dict:
    """Return descriptive market signals derived only from verified observations.

    Movement and promotion statistics use verified, INR observations whose
    normalized units match the local product unit. Current product-position
    signals use each mapping's latest verified observation and exclude stale
    or incompatible records. Limits are explicit and surfaced in coverage.
    """
    now = evaluated_at or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("evaluated_at must be timezone-aware.")
    now = now.astimezone(timezone.utc)
    window_start = now - timedelta(days=window_days)

    mapping_count = db.execute(
        select(func.count())
        .select_from(CompetitorProductMapping)
        .join(
            MarketCompetitor,
            and_(
                MarketCompetitor.business_id == CompetitorProductMapping.business_id,
                MarketCompetitor.id == CompetitorProductMapping.competitor_id,
            ),
        )
        .where(
            CompetitorProductMapping.business_id == business_id,
            MarketCompetitor.is_active.is_(True),
        )
    ).scalar_one()

    mapping_rows = db.execute(
        select(CompetitorProductMapping, MarketCompetitor, Product)
        .join(
            MarketCompetitor,
            and_(
                MarketCompetitor.business_id == CompetitorProductMapping.business_id,
                MarketCompetitor.id == CompetitorProductMapping.competitor_id,
            ),
        )
        .join(
            Product,
            and_(
                Product.business_id == CompetitorProductMapping.business_id,
                Product.sku == CompetitorProductMapping.local_sku,
            ),
        )
        .where(
            CompetitorProductMapping.business_id == business_id,
            MarketCompetitor.is_active.is_(True),
        )
        .order_by(
            Product.product_name.asc(),
            Product.sku.asc(),
            MarketCompetitor.name.asc(),
            CompetitorProductMapping.id.asc(),
        )
        .limit(MAX_ANALYZED_MAPPINGS)
    ).all()

    mappings_by_id = {mapping.id: (mapping, competitor, product) for mapping, competitor, product in mapping_rows}
    mapping_ids = list(mappings_by_id)
    mappings_truncated = mapping_count > len(mapping_rows)

    status_counts = []
    if mapping_ids:
        status_counts = db.execute(
            select(MarketObservation.verification_status, func.count())
            .where(
                MarketObservation.business_id == business_id,
                MarketObservation.mapping_id.in_(mapping_ids),
                MarketObservation.observed_at >= window_start,
                MarketObservation.observed_at <= now,
            )
            .group_by(MarketObservation.verification_status)
        ).all()
    counts_by_status = {status: int(count) for status, count in status_counts}

    verified_total_in_window = counts_by_status.get("verified", 0)
    verified_rows = []
    observations_truncated = False
    if mapping_ids:
        verified_query = (
            select(MarketObservation)
            .where(
                MarketObservation.business_id == business_id,
                MarketObservation.mapping_id.in_(mapping_ids),
                MarketObservation.verification_status == "verified",
                MarketObservation.observed_at >= window_start,
                MarketObservation.observed_at <= now,
            )
            .order_by(MarketObservation.observed_at.desc(), MarketObservation.id.desc())
            .limit(MAX_ANALYZED_OBSERVATIONS)
        )
        verified_rows = db.execute(verified_query).scalars().all()
        observations_truncated = verified_total_in_window > len(verified_rows)

    observations_by_mapping: dict[uuid.UUID, list[MarketObservation]] = defaultdict(list)
    for observation in verified_rows:
        observations_by_mapping[observation.mapping_id].append(observation)

    # Current coverage uses the latest verified observation across all time,
    # not only observations inside the selected historical window.
    latest_verified: dict[uuid.UUID, MarketObservation] = {}
    if mapping_ids:
        ranked_latest = (
            select(
                MarketObservation.id.label("observation_id"),
                MarketObservation.mapping_id.label("mapping_id"),
                func.row_number()
                .over(
                    partition_by=MarketObservation.mapping_id,
                    order_by=(
                        MarketObservation.observed_at.desc(),
                        MarketObservation.captured_at.desc(),
                        MarketObservation.id.desc(),
                    ),
                )
                .label("observation_rank"),
            )
            .where(
                MarketObservation.business_id == business_id,
                MarketObservation.mapping_id.in_(mapping_ids),
                MarketObservation.verification_status == "verified",
            )
            .subquery()
        )
        latest_rows = db.execute(
            select(MarketObservation)
            .join(ranked_latest, ranked_latest.c.observation_id == MarketObservation.id)
            .where(ranked_latest.c.observation_rank == 1)
        ).scalars().all()
        latest_verified = {item.mapping_id: item for item in latest_rows}

    with_verified = 0
    current_comparable = 0
    missing = 0
    incompatible = 0
    stale = 0
    current_by_sku: dict[str, list[tuple[MarketCompetitor, Product, MarketObservation]]] = defaultdict(list)

    for mapping_id, (mapping, competitor, product) in mappings_by_id.items():
        observation = latest_verified.get(mapping_id)
        if observation is None:
            missing += 1
            continue

        with_verified += 1
        is_stale = (now - observation.observed_at) > timedelta(days=stale_after_days)
        is_compatible = _is_comparable(observation, product) and product.selling_price > 0

        if not is_compatible:
            incompatible += 1
        if is_stale:
            stale += 1
        if is_compatible and not is_stale:
            current_comparable += 1
            current_by_sku[product.sku].append((competitor, product, observation))

    analyzed_mapping_count = len(mapping_rows)
    verified_mapping_coverage = _percentage(
        Decimal(with_verified), Decimal(analyzed_mapping_count)
    ) if analyzed_mapping_count else Decimal("0.00")
    comparable_mapping_coverage = _percentage(
        Decimal(current_comparable), Decimal(analyzed_mapping_count)
    ) if analyzed_mapping_count else Decimal("0.00")

    # Build per-mapping price movement and promotion observation patterns.
    price_movements = []
    promotion_patterns = []
    for mapping_id, observations in observations_by_mapping.items():
        mapping_data = mappings_by_id.get(mapping_id)
        if mapping_data is None:
            continue
        mapping, competitor, product = mapping_data
        comparable = [item for item in observations if _is_comparable(item, product)]
        comparable.sort(key=lambda item: (item.observed_at, item.id))
        if not comparable:
            continue

        promotion_rows = [item for item in comparable if item.is_promotion]
        if promotion_rows:
            promotion_patterns.append(
                {
                    "mapping_id": mapping.id,
                    "competitor_id": competitor.id,
                    "competitor_name": competitor.name,
                    "local_sku": product.sku,
                    "product_name": product.product_name,
                    "currency_code": LOCAL_CATALOG_CURRENCY,
                    "price_unit": product.unit,
                    "verified_observation_count": len(comparable),
                    "promotion_observation_count": len(promotion_rows),
                    "promotion_observation_rate_percent": _percentage(
                        Decimal(len(promotion_rows)), Decimal(len(comparable))
                    ),
                    "distinct_promotion_dates": len({item.observed_at.date() for item in promotion_rows}),
                    "first_promotion_at": promotion_rows[0].observed_at,
                    "latest_promotion_at": promotion_rows[-1].observed_at,
                }
            )

        if len(comparable) < 2:
            continue
        prices = [item.observed_price for item in comparable]
        first = comparable[0]
        latest = comparable[-1]
        change = latest.observed_price - first.observed_price
        change_percent = _percentage(change, first.observed_price)
        average = sum(prices, Decimal("0")) / Decimal(len(prices))
        variance = sum(((price - average) ** 2 for price in prices), Decimal("0")) / Decimal(len(prices))
        standard_deviation = variance.sqrt()
        volatility = _percentage(standard_deviation, average)
        if change > 0:
            direction = "increasing"
        elif change < 0:
            direction = "decreasing"
        else:
            direction = "unchanged"
        price_movements.append(
            {
                "mapping_id": mapping.id,
                "competitor_id": competitor.id,
                "competitor_name": competitor.name,
                "local_sku": product.sku,
                "product_name": product.product_name,
                "local_selling_price": product.selling_price,
                "currency_code": LOCAL_CATALOG_CURRENCY,
                "price_unit": product.unit,
                "observation_count": len(comparable),
                "first_observed_at": first.observed_at,
                "first_observed_price": _money(first.observed_price),
                "latest_observed_at": latest.observed_at,
                "latest_observed_price": _money(latest.observed_price),
                "price_change_amount": _money(change),
                "price_change_percent": change_percent,
                "minimum_observed_price": _money(min(prices)),
                "maximum_observed_price": _money(max(prices)),
                "average_observed_price": _money(average),
                "volatility_percent": volatility,
                "price_direction": direction,
                "promotion_observation_count": len(promotion_rows),
                "is_stale": (now - latest.observed_at) > timedelta(days=stale_after_days),
            }
        )

    price_movements.sort(
        key=lambda item: (abs(item["price_change_percent"]), item["latest_observed_at"]),
        reverse=True,
    )
    promotion_patterns.sort(
        key=lambda item: (item["promotion_observation_count"], item["latest_promotion_at"]),
        reverse=True,
    )

    # One latest current comparable observation per competitor and local SKU
    # contributes to a product's competitor median (no duplicated competitor
    # weight when multiple mappings exist for the same competitor/product).
    latest_by_competitor_sku: dict[tuple[str, uuid.UUID], tuple[MarketCompetitor, Product, MarketObservation]] = {}
    for sku, rows in current_by_sku.items():
        for competitor, product, observation in rows:
            key = (sku, competitor.id)
            previous = latest_by_competitor_sku.get(key)
            if previous is None or observation.observed_at > previous[2].observed_at:
                latest_by_competitor_sku[key] = (competitor, product, observation)

    opportunity_groups: dict[str, list[tuple[MarketCompetitor, Product, MarketObservation]]] = defaultdict(list)
    for (sku, _competitor_id), row in latest_by_competitor_sku.items():
        opportunity_groups[sku].append(row)

    product_opportunities = []
    for sku, rows in opportunity_groups.items():
        rows.sort(key=lambda row: row[0].name.casefold())
        product = rows[0][1]
        competitor_prices = [row[2].observed_price for row in rows]
        count = len(rows)
        median_price = _median(competitor_prices) if count >= 2 else None
        min_price = min(competitor_prices) if count >= 2 else None
        max_price = max(competitor_prices) if count >= 2 else None
        amount = None
        percent = None
        signal = "insufficient_competitor_coverage"
        if median_price is not None:
            amount = _money(product.selling_price - median_price)
            percent = _percentage(amount, median_price)
            if amount < 0:
                signal = "local_price_below_competitor_median"
            elif amount > 0:
                signal = "local_price_above_competitor_median"
            else:
                signal = "price_parity_with_competitor_median"
        product_opportunities.append(
            {
                "local_sku": sku,
                "product_name": product.product_name,
                "local_selling_price": product.selling_price,
                "currency_code": LOCAL_CATALOG_CURRENCY,
                "price_unit": product.unit,
                "comparable_competitor_count": count,
                "median_competitor_price": _money(median_price) if median_price is not None else None,
                "minimum_competitor_price": _money(min_price) if min_price is not None else None,
                "maximum_competitor_price": _money(max_price) if max_price is not None else None,
                "local_minus_median_amount": amount,
                "local_minus_median_percent": percent,
                "signal": signal,
            }
        )

    signal_order = {
        "local_price_above_competitor_median": 0,
        "local_price_below_competitor_median": 1,
        "price_parity_with_competitor_median": 2,
        "insufficient_competitor_coverage": 3,
    }
    product_opportunities.sort(
        key=lambda item: (signal_order[item["signal"]], item["local_sku"])
    )

    return {
        "business_id": business_id,
        "generated_at": now,
        "window_days": window_days,
        "window_start": window_start,
        "stale_after_days": stale_after_days,
        "local_currency_code": LOCAL_CATALOG_CURRENCY,
        "coverage": {
            "analyzed_active_mappings": analyzed_mapping_count,
            "total_active_mappings": int(mapping_count),
            "mappings_with_verified_observation": with_verified,
            "mappings_with_current_comparable_price": current_comparable,
            "mappings_missing_verified_observation": missing,
            "mappings_with_incompatible_latest_price": incompatible,
            "mappings_with_stale_latest_price": stale,
            "verified_observations_in_window": verified_total_in_window,
            "unverified_observations_in_window": counts_by_status.get("unverified", 0),
            "rejected_observations_in_window": counts_by_status.get("rejected", 0),
            "verified_mapping_coverage_percent": verified_mapping_coverage,
            "current_comparable_mapping_coverage_percent": comparable_mapping_coverage,
            "mappings_truncated": mappings_truncated,
        },
        "price_movements": price_movements,
        "promotion_patterns": promotion_patterns,
        "product_opportunities": product_opportunities,
        "analysis_notes": [
            "Movement and promotion rates count verified observations, not unique campaigns or continuous promotion duration.",
            "Only INR observations with an exact normalized match to the catalogue unit are used for comparable analytics.",
            "Current product-position signals use each competitor's latest verified observation and exclude stale or incompatible prices.",
            "Price-position signals are descriptive, not recommendations. They do not account for margin, demand elasticity, stock, or customer behaviour.",
            "Coverage percentages describe the analyzed active mappings. Check the truncation flag when the active mapping count exceeds the analysis limit.",
        ],
        "observations_truncated": observations_truncated,
    }
