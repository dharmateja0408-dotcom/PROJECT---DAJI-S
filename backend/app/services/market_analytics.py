import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    CompetitorProductMapping,
    MarketCompetitor,
    MarketDataSource,
    MarketObservation,
    Product,
)


# The current product catalogue/import format has no currency column, while
# DAJIS's existing retail UI presents catalogue and sales amounts in INR.
# Do not infer FX rates. Comparisons in this milestone are INR-only.
LOCAL_CATALOG_CURRENCY = "INR"
MONEY_QUANTUM = Decimal("0.01")
PERCENT_QUANTUM = Decimal("0.01")


class MarketAnalyticsResourceNotFound(Exception):
    pass


def _normalized_unit(value: str) -> str:
    return " ".join(value.split()).casefold()


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def _percentage(value: Decimal) -> Decimal:
    return value.quantize(PERCENT_QUANTUM, rounding=ROUND_HALF_UP)


def get_market_price_comparison(
    db: Session,
    *,
    business_id: uuid.UUID,
    sku: str | None = None,
    stale_after_days: int = 7,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """Compare current catalogue prices with each mapping's latest verified observation.

    The latest verified observation is selected independently per mapping. A newer
    unverified/rejected record never replaces it. Currency conversion and unit
    conversion are deliberately not attempted.
    """
    ranked_verified = (
        select(
            MarketObservation.mapping_id.label("mapping_id"),
            MarketObservation.id.label("observation_id"),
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
            MarketObservation.verification_status == "verified",
        )
        .subquery()
    )

    observation_counts = (
        select(
            MarketObservation.mapping_id.label("mapping_id"),
            func.sum(
                case((MarketObservation.verification_status == "verified", 1), else_=0)
            ).label("verified_count"),
            func.sum(
                case((MarketObservation.verification_status == "unverified", 1), else_=0)
            ).label("unverified_count"),
            func.sum(
                case((MarketObservation.verification_status == "rejected", 1), else_=0)
            ).label("rejected_count"),
        )
        .where(MarketObservation.business_id == business_id)
        .group_by(MarketObservation.mapping_id)
        .subquery()
    )

    base = (
        select(
            CompetitorProductMapping,
            MarketCompetitor,
            Product,
            MarketObservation,
            MarketDataSource,
            observation_counts.c.verified_count,
            observation_counts.c.unverified_count,
            observation_counts.c.rejected_count,
        )
        .select_from(CompetitorProductMapping)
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
        .outerjoin(
            ranked_verified,
            and_(
                ranked_verified.c.mapping_id == CompetitorProductMapping.id,
                ranked_verified.c.observation_rank == 1,
            ),
        )
        .outerjoin(
            MarketObservation,
            MarketObservation.id == ranked_verified.c.observation_id,
        )
        .outerjoin(
            MarketDataSource,
            and_(
                MarketDataSource.business_id == CompetitorProductMapping.business_id,
                MarketDataSource.id == MarketObservation.source_id,
            ),
        )
        .outerjoin(
            observation_counts,
            observation_counts.c.mapping_id == CompetitorProductMapping.id,
        )
        .where(
            CompetitorProductMapping.business_id == business_id,
            MarketCompetitor.is_active.is_(True),
        )
    )
    if sku:
        base = base.where(CompetitorProductMapping.local_sku == sku.strip())

    total = db.execute(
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
            *([CompetitorProductMapping.local_sku == sku.strip()] if sku else []),
        )
    ).scalar_one()

    rows = db.execute(
        base.order_by(
            Product.product_name.asc(),
            Product.sku.asc(),
            MarketCompetitor.name.asc(),
            CompetitorProductMapping.id.asc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    now = datetime.now(timezone.utc)
    items = []
    comparable_count = 0
    no_verified_count = 0
    incompatible_count = 0
    stale_count = 0

    for mapping, competitor, product, observation, source, verified_count, unverified_count, rejected_count in rows:
        status = "no_verified_observation"
        position = None
        difference = None
        difference_percent = None
        stale = None

        if observation is None:
            no_verified_count += 1
        else:
            stale = (now - observation.observed_at) > timedelta(days=stale_after_days)
            if stale:
                stale_count += 1

            if observation.currency_code.upper() != LOCAL_CATALOG_CURRENCY:
                status = "currency_mismatch"
            elif _normalized_unit(observation.price_unit) != _normalized_unit(product.unit):
                status = "unit_mismatch"
            elif product.selling_price <= 0:
                status = "local_price_not_positive"
            else:
                status = "comparable"
                difference = _money(observation.observed_price - product.selling_price)
                difference_percent = _percentage(
                    (difference / product.selling_price) * Decimal("100")
                )
                if difference < 0:
                    position = "competitor_cheaper"
                elif difference > 0:
                    position = "competitor_more_expensive"
                else:
                    position = "same_price"
                comparable_count += 1

            if status not in ("comparable", "no_verified_observation"):
                incompatible_count += 1

        items.append(
            {
                "mapping_id": mapping.id,
                "competitor_id": competitor.id,
                "competitor_name": competitor.name,
                "local_sku": product.sku,
                "product_name": product.product_name,
                "local_selling_price": product.selling_price,
                "local_currency_code": LOCAL_CATALOG_CURRENCY,
                "local_price_unit": product.unit,
                "observation_id": observation.id if observation else None,
                "observed_at": observation.observed_at if observation else None,
                "captured_at": observation.captured_at if observation else None,
                "competitor_price": observation.observed_price if observation else None,
                "competitor_currency_code": observation.currency_code if observation else None,
                "competitor_price_unit": observation.price_unit if observation else None,
                "source_id": observation.source_id if observation else None,
                "source_name": source.name if source else None,
                "is_promotion": observation.is_promotion if observation else False,
                "promotion_description": observation.promotion_description if observation else None,
                "comparison_status": status,
                "price_position": position,
                "price_difference_amount": difference,
                "price_difference_percent": difference_percent,
                "is_stale": stale,
                "verified_observation_count": int(verified_count or 0),
                "unverified_observation_count": int(unverified_count or 0),
                "rejected_observation_count": int(rejected_count or 0),
            }
        )

    return {
        "business_id": business_id,
        "generated_at": now,
        "local_currency_code": LOCAL_CATALOG_CURRENCY,
        "stale_after_days": stale_after_days,
        "total_mappings": total,
        "returned_items_count": len(items),
        "returned_comparable_count": comparable_count,
        "returned_no_verified_observation_count": no_verified_count,
        "returned_incompatible_count": incompatible_count,
        "returned_stale_count": stale_count,
        "items": items,
    }


def get_market_price_history(
    db: Session,
    *,
    business_id: uuid.UUID,
    mapping_id: uuid.UUID,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = 200,
) -> dict:
    mapping_row = db.execute(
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
            CompetitorProductMapping.id == mapping_id,
        )
    ).one_or_none()
    if mapping_row is None:
        raise MarketAnalyticsResourceNotFound("Product mapping not found in this business.")

    mapping, competitor, product = mapping_row
    stmt = (
        select(MarketObservation, MarketDataSource)
        .join(
            MarketDataSource,
            and_(
                MarketDataSource.business_id == MarketObservation.business_id,
                MarketDataSource.id == MarketObservation.source_id,
            ),
        )
        .where(
            MarketObservation.business_id == business_id,
            MarketObservation.mapping_id == mapping_id,
            MarketObservation.verification_status == "verified",
        )
    )
    if observed_from is not None:
        stmt = stmt.where(MarketObservation.observed_at >= observed_from)
    if observed_to is not None:
        stmt = stmt.where(MarketObservation.observed_at <= observed_to)

    observations = db.execute(
        stmt.order_by(MarketObservation.observed_at.asc(), MarketObservation.id.asc()).limit(limit)
    ).all()

    return {
        "business_id": business_id,
        "mapping_id": mapping.id,
        "competitor_id": competitor.id,
        "competitor_name": competitor.name,
        "local_sku": product.sku,
        "product_name": product.product_name,
        "observations": [
            {
                "observation_id": observation.id,
                "observed_at": observation.observed_at,
                "captured_at": observation.captured_at,
                "observed_price": observation.observed_price,
                "currency_code": observation.currency_code,
                "price_unit": observation.price_unit,
                "is_promotion": observation.is_promotion,
                "promotion_description": observation.promotion_description,
                "source_id": observation.source_id,
                "source_name": source.name,
                "source_reference_url": observation.source_reference_url,
            }
            for observation, source in observations
        ],
    }


def list_market_promotions(
    db: Session,
    *,
    business_id: uuid.UUID,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    stmt = (
        select(MarketObservation, CompetitorProductMapping, MarketCompetitor, Product, MarketDataSource)
        .join(
            CompetitorProductMapping,
            and_(
                CompetitorProductMapping.business_id == MarketObservation.business_id,
                CompetitorProductMapping.id == MarketObservation.mapping_id,
            ),
        )
        .join(
            MarketCompetitor,
            and_(
                MarketCompetitor.business_id == MarketObservation.business_id,
                MarketCompetitor.id == MarketObservation.competitor_id,
            ),
        )
        .join(
            Product,
            and_(
                Product.business_id == CompetitorProductMapping.business_id,
                Product.sku == CompetitorProductMapping.local_sku,
            ),
        )
        .join(
            MarketDataSource,
            and_(
                MarketDataSource.business_id == MarketObservation.business_id,
                MarketDataSource.id == MarketObservation.source_id,
            ),
        )
        .where(
            MarketObservation.business_id == business_id,
            MarketObservation.verification_status == "verified",
            MarketObservation.is_promotion.is_(True),
            MarketCompetitor.is_active.is_(True),
        )
    )
    if observed_from is not None:
        stmt = stmt.where(MarketObservation.observed_at >= observed_from)
    if observed_to is not None:
        stmt = stmt.where(MarketObservation.observed_at <= observed_to)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(
        stmt.order_by(MarketObservation.observed_at.desc(), MarketObservation.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    items = []
    for observation, mapping, competitor, product, source in rows:
        items.append(
            {
                "observation_id": observation.id,
                "mapping_id": mapping.id,
                "competitor_id": competitor.id,
                "competitor_name": competitor.name,
                "local_sku": product.sku,
                "product_name": product.product_name,
                "observed_at": observation.observed_at,
                "observed_price": observation.observed_price,
                "currency_code": observation.currency_code,
                "price_unit": observation.price_unit,
                "promotion_description": observation.promotion_description,
                "source_id": source.id,
                "source_name": source.name,
                "source_reference_url": observation.source_reference_url,
            }
        )
    return {"business_id": business_id, "total": total, "items": items}
