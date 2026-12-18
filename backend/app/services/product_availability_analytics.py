from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.db.models import Product, ProductAvailability


ZERO_PERCENT = Decimal("0.00")


def _percentage(numerator: int, denominator: int) -> Decimal:
    """Return a percentage rounded to two decimal places."""
    if denominator <= 0:
        return ZERO_PERCENT

    return (
        Decimal(numerator) * Decimal("100") / Decimal(denominator)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _percentage_or_none(
    numerator: int,
    denominator: int,
) -> Decimal | None:
    """Return None when no observed minutes exist."""
    if denominator <= 0:
        return None

    return _percentage(numerator, denominator)


def get_product_availability_summary(
    db: Session,
    *,
    business_id: UUID,
    start_date: date,
    end_date: date,
    product_limit: int = 50,
) -> dict:
    """
    Summarize daily product availability evidence for an inclusive date range.

    A missing record is an unrecorded calendar product-day. It is not
    proof that the product was available, unavailable, or even trading.

    Only complete observations are classified as confirmed stockout or
    complete no-stockout days. Partial observations contribute to observed
    minute totals but are never classified as full-day outcomes.
    """
    if start_date > end_date:
        raise ValueError("start_date must be on or before end_date.")

    if product_limit < 1:
        raise ValueError("product_limit must be at least 1.")

    calendar_days = (end_date - start_date).days + 1

    evidence_exists = ProductAvailability.id.is_not(None)
    complete_observation = ProductAvailability.observation_complete.is_(True)

    full_stockout = and_(
        evidence_exists,
        complete_observation,
        ProductAvailability.available_minutes == 0,
    )

    partial_stockout = and_(
        evidence_exists,
        complete_observation,
        ProductAvailability.available_minutes > 0,
        ProductAvailability.available_minutes
        < ProductAvailability.observed_minutes,
    )

    complete_no_stockout = and_(
        evidence_exists,
        complete_observation,
        ProductAvailability.available_minutes
        == ProductAvailability.observed_minutes,
    )

    partial_observation = and_(
        evidence_exists,
        ProductAvailability.observation_complete.is_(False),
    )

    availability_join = and_(
        ProductAvailability.business_id == Product.business_id,
        ProductAvailability.sku == Product.sku,
        ProductAvailability.availability_date >= start_date,
        ProductAvailability.availability_date <= end_date,
    )

    statement = (
        select(
            Product.sku.label("sku"),
            Product.product_name.label("product_name"),
            Product.category.label("category"),
            func.count(ProductAvailability.id).label("evidence_days"),
            func.coalesce(
                func.sum(case((and_(evidence_exists, complete_observation), 1), else_=0)),
                0,
            ).label("complete_observation_days"),
            func.coalesce(
                func.sum(case((partial_observation, 1), else_=0)),
                0,
            ).label("partial_observation_days"),
            func.coalesce(
                func.sum(case((full_stockout, 1), else_=0)),
                0,
            ).label("full_stockout_days"),
            func.coalesce(
                func.sum(case((partial_stockout, 1), else_=0)),
                0,
            ).label("partial_stockout_days"),
            func.coalesce(
                func.sum(case((complete_no_stockout, 1), else_=0)),
                0,
            ).label("complete_no_stockout_days"),
            func.coalesce(
                func.sum(
                    case(
                        (evidence_exists, ProductAvailability.observed_minutes),
                        else_=0,
                    )
                ),
                0,
            ).label("observed_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (evidence_exists, ProductAvailability.available_minutes),
                        else_=0,
                    )
                ),
                0,
            ).label("available_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            evidence_exists,
                            ProductAvailability.observed_minutes
                            - ProductAvailability.available_minutes,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("observed_unavailable_minutes"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(evidence_exists, complete_observation),
                            ProductAvailability.observed_minutes
                            - ProductAvailability.available_minutes,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("complete_observation_unavailable_minutes"),
        )
        .outerjoin(ProductAvailability, availability_join)
        .where(Product.business_id == business_id)
        .group_by(
            Product.id,
            Product.sku,
            Product.product_name,
            Product.category,
        )
        .order_by(Product.sku.asc())
    )

    rows = list(db.execute(statement).all())

    catalogue_product_count = len(rows)
    product_day_slots = catalogue_product_count * calendar_days

    totals = {
        "products_with_evidence": 0,
        "evidence_product_days": 0,
        "complete_observation_product_days": 0,
        "partial_observation_product_days": 0,
        "full_stockout_product_days": 0,
        "partial_stockout_product_days": 0,
        "complete_no_stockout_product_days": 0,
        "observed_minutes": 0,
        "available_minutes": 0,
        "observed_unavailable_minutes": 0,
        "complete_observation_unavailable_minutes": 0,
    }

    products = []

    for row in rows:
        evidence_days = int(row.evidence_days or 0)
        complete_days = int(row.complete_observation_days or 0)
        partial_days = int(row.partial_observation_days or 0)
        unknown_days = calendar_days - evidence_days

        observed_minutes = int(row.observed_minutes or 0)
        available_minutes = int(row.available_minutes or 0)

        product = {
            "sku": row.sku,
            "product_name": row.product_name,
            "category": row.category,
            "evidence_days": evidence_days,
            "complete_observation_days": complete_days,
            "partial_observation_days": partial_days,
            "unknown_calendar_days": unknown_days,
            "full_stockout_days": int(row.full_stockout_days or 0),
            "partial_stockout_days": int(row.partial_stockout_days or 0),
            "complete_no_stockout_days": int(
                row.complete_no_stockout_days or 0
            ),
            "observed_minutes": observed_minutes,
            "available_minutes": available_minutes,
            "observed_unavailable_minutes": int(
                row.observed_unavailable_minutes or 0
            ),
            "complete_observation_unavailable_minutes": int(
                row.complete_observation_unavailable_minutes or 0
            ),
            "evidence_coverage_percent": _percentage(
                evidence_days,
                calendar_days,
            ),
            "complete_observation_coverage_percent": _percentage(
                complete_days,
                calendar_days,
            ),
            "observed_availability_percent": _percentage_or_none(
                available_minutes,
                observed_minutes,
            ),
        }

        products.append(product)

        totals["products_with_evidence"] += int(evidence_days > 0)
        totals["evidence_product_days"] += evidence_days
        totals["complete_observation_product_days"] += complete_days
        totals["partial_observation_product_days"] += partial_days
        totals["full_stockout_product_days"] += product["full_stockout_days"]
        totals["partial_stockout_product_days"] += product["partial_stockout_days"]
        totals["complete_no_stockout_product_days"] += (
            product["complete_no_stockout_days"]
        )
        totals["observed_minutes"] += observed_minutes
        totals["available_minutes"] += available_minutes
        totals["observed_unavailable_minutes"] += (
            product["observed_unavailable_minutes"]
        )
        totals["complete_observation_unavailable_minutes"] += (
            product["complete_observation_unavailable_minutes"]
        )

    # The catalogue-wide totals above include every product. Only the
    # detailed product rows are limited for response-size control.
    returned_products = products[:product_limit]

    return {
        "business_id": business_id,
        "requested_start_date": start_date,
        "requested_end_date": end_date,
        "calendar_days": calendar_days,
        "catalogue_product_count": catalogue_product_count,
        "product_day_slots": product_day_slots,
        "products_with_evidence": totals["products_with_evidence"],
        "products_without_evidence": (
            catalogue_product_count - totals["products_with_evidence"]
        ),
        "evidence_product_days": totals["evidence_product_days"],
        "complete_observation_product_days": (
            totals["complete_observation_product_days"]
        ),
        "partial_observation_product_days": (
            totals["partial_observation_product_days"]
        ),
        "unknown_product_days": (
            product_day_slots - totals["evidence_product_days"]
        ),
        "full_stockout_product_days": totals["full_stockout_product_days"],
        "partial_stockout_product_days": (
            totals["partial_stockout_product_days"]
        ),
        "complete_no_stockout_product_days": (
            totals["complete_no_stockout_product_days"]
        ),
        "observed_minutes": totals["observed_minutes"],
        "available_minutes": totals["available_minutes"],
        "observed_unavailable_minutes": (
            totals["observed_unavailable_minutes"]
        ),
        "complete_observation_unavailable_minutes": (
            totals["complete_observation_unavailable_minutes"]
        ),
        "evidence_coverage_percent": _percentage(
            totals["evidence_product_days"],
            product_day_slots,
        ),
        "complete_observation_coverage_percent": _percentage(
            totals["complete_observation_product_days"],
            product_day_slots,
        ),
        "observed_availability_percent": _percentage_or_none(
            totals["available_minutes"],
            totals["observed_minutes"],
        ),
        "products_returned": len(returned_products),
        "products_truncated": catalogue_product_count - len(returned_products),
        "products": returned_products,
    }
