from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, distinct, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    InventorySnapshot,
    Product,
    SalesLineItem,
)
from app.services.sales_coverage import get_sales_coverage_summary
from app.services.product_availability_analytics import (
    get_product_availability_summary,
)


MINIMUM_HISTORY_DAYS = 28
RECOMMENDED_HISTORY_DAYS = 84
INVENTORY_FRESHNESS_DAYS = 7
ZERO = Decimal("0.00")


def get_predictive_readiness(
    db: Session,
    *,
    business_id: UUID,
    business_timezone: str,
    lookback_days: int = 90,
    evaluated_at: datetime | None = None,
) -> dict:
    """
    Assess whether current business data is suitable for predictive work.

    Missing sales dates are only considered verified zero-sales dates
    when they fall inside an active, matching-timezone coverage declaration.

    Product-level observed sales are not equivalent to unconstrained
    demand. Stockout-adjusted demand remains unavailable until product
    availability evidence is collected.
    """
    zone = ZoneInfo(business_timezone)

    now = evaluated_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("evaluated_at must be timezone-aware.")

    business_today = now.astimezone(zone).date()
    period_end = business_today - timedelta(days=1)
    period_start = period_end - timedelta(days=lookback_days - 1)

    local_start = datetime.combine(
        period_start,
        time.min,
        tzinfo=zone,
    ).astimezone(timezone.utc)

    local_end = datetime.combine(
        business_today,
        time.min,
        tzinfo=zone,
    ).astimezone(timezone.utc)

    coverage = get_sales_coverage_summary(
        db,
        business_id=business_id,
        business_timezone=business_timezone,
        start_date=period_start,
        end_date=period_end,
    )

    availability_summary = get_product_availability_summary(
        db,
        business_id=business_id,
        start_date=period_start,
        end_date=period_end,
        product_limit=50,
    )

    local_sale_date = cast(
        func.timezone(
            business_timezone,
            SalesLineItem.transaction_date,
        ),
        Date,
    )

    sales_statement = select(
        func.count(
            distinct(SalesLineItem.transaction_id)
        ).label("transaction_count"),
        func.count(
            distinct(local_sale_date)
        ).label("sales_days"),
        func.count(
            distinct(SalesLineItem.sku)
        ).label("products_with_sales"),
        func.coalesce(
            func.sum(SalesLineItem.net_amount),
            ZERO,
        ).label("revenue"),
        func.coalesce(
            func.sum(SalesLineItem.quantity),
            Decimal("0.000"),
        ).label("units_sold"),
    ).where(
        SalesLineItem.business_id == business_id,
        SalesLineItem.transaction_date >= local_start,
        SalesLineItem.transaction_date < local_end,
    )

    sales = db.execute(sales_statement).one()

    transaction_count = int(sales.transaction_count or 0)
    sales_days = int(sales.sales_days or 0)
    products_with_sales = int(sales.products_with_sales or 0)
    revenue = Decimal(sales.revenue or ZERO)
    units_sold = Decimal(sales.units_sold or Decimal("0.000"))

    product_statement = select(
        func.count(Product.id).label("product_count"),
        func.count(
            Product.id
        ).filter(
            Product.supplier_lead_time_days.is_(None)
        ).label("missing_lead_time"),
        func.count(
            Product.id
        ).filter(
            Product.reorder_level.is_(None)
        ).label("missing_reorder_level"),
    ).where(Product.business_id == business_id)

    products = db.execute(product_statement).one()

    catalogue_product_count = int(products.product_count or 0)
    missing_lead_time = int(products.missing_lead_time or 0)
    missing_reorder_level = int(products.missing_reorder_level or 0)

    latest_per_sku = (
        select(
            InventorySnapshot.sku.label("sku"),
            func.max(
                InventorySnapshot.snapshot_date
            ).label("latest_date"),
        )
        .where(InventorySnapshot.business_id == business_id)
        .group_by(InventorySnapshot.sku)
        .subquery()
    )

    inventory_statement = select(
        func.count(latest_per_sku.c.sku).label("products_with_snapshot"),
        func.max(latest_per_sku.c.latest_date).label("latest_date"),
        func.count(
            latest_per_sku.c.sku
        ).filter(
            latest_per_sku.c.latest_date
            < business_today - timedelta(days=INVENTORY_FRESHNESS_DAYS)
        ).label("stale_products"),
    )

    inventory = db.execute(inventory_statement).one()

    products_with_snapshot = int(
        inventory.products_with_snapshot or 0
    )
    products_without_snapshot = max(
        catalogue_product_count - products_with_snapshot,
        0,
    )
    stale_inventory_products = int(inventory.stale_products or 0)
    latest_inventory_date = inventory.latest_date

    enough_history = (
        lookback_days >= MINIMUM_HISTORY_DAYS
        and coverage["is_complete"]
    )

    has_sales = transaction_count > 0 and sales_days > 0

    revenue_ready = enough_history and has_sales

    observed_product_sales_ready = (
        revenue_ready and products_with_sales > 0
    )

    # Daily product availability is not yet recorded. Inventory snapshots
    # alone cannot establish whether an item was available on every day.
    stockout_adjusted_demand_ready = False
    reorder_ready = False

    # Only these blockers prevent revenue forecasting.
    blockers = []

    # These limitations belong to separate predictive capabilities.
    capability_limitations = [
        "Stockout-adjusted demand forecasting is not enabled: availability "
        "coverage, observation completeness, and the demand-correction "
        "methodology still require validation.",
        "Automated reorder recommendations are not enabled: validated "
        "stockout-adjusted demand and complete product-planning inputs "
        "are required.",
    ]

    warnings = [
        "Sales coverage is a business owner/manager declaration. "
        "It is not independent proof of POS completeness.",
    ]

    if availability_summary["evidence_product_days"] == 0:
        warnings.append(
            "Daily product availability evidence has not been recorded "
            "in the requested history period; availability remains unknown."
        )
    else:
        warnings.append(
            "Daily product availability evidence covers "
            f"{availability_summary['evidence_coverage_percent']}% of "
            "product-calendar dates; complete observations cover "
            f"{availability_summary['complete_observation_coverage_percent']}%. "
            f"{availability_summary['unknown_product_days']} product-calendar "
            "dates are unrecorded and "
            f"{availability_summary['partial_observation_product_days']} "
            "dates contain partial observations."
        )

    warnings.append(
        "Observed product sales can understate demand during stockouts. "
        "Availability evidence is descriptive and does not itself establish "
        "unconstrained customer demand."
    )

    if not coverage["is_complete"]:
        blockers.append(
            "The requested history period does not have complete active "
            "sales coverage declarations."
        )

    if lookback_days < MINIMUM_HISTORY_DAYS:
        blockers.append(
            f"At least {MINIMUM_HISTORY_DAYS} days of history are required "
            "for the initial forecasting baseline."
        )

    if not has_sales:
        blockers.append(
            "No sales transactions were recorded in the requested period."
        )

    if lookback_days < RECOMMENDED_HISTORY_DAYS:
        warnings.append(
            f"{RECOMMENDED_HISTORY_DAYS} days of verified history are "
            "recommended for stronger weekly-pattern evaluation."
        )

    if products_without_snapshot:
        warnings.append(
            f"{products_without_snapshot} catalogue products have no "
            "inventory snapshot. Current inventory is needed for reorder "
            "planning, not revenue forecasting."
        )

    if stale_inventory_products:
        warnings.append(
            f"{stale_inventory_products} products have inventory snapshots "
            f"older than {INVENTORY_FRESHNESS_DAYS} days. Refreshing inventory "
            "supports reorder planning, not revenue forecasting."
        )

    if missing_lead_time:
        warnings.append(
            f"{missing_lead_time} products have no supplier lead-time value. "
            "This is a reorder-planning input, not a revenue forecast requirement."
        )

    if missing_reorder_level:
        warnings.append(
            f"{missing_reorder_level} products have no configured reorder "
            "level. This is a reorder-planning input, not a revenue forecast "
            "requirement."
        )

    return {
        "business_id": business_id,
        "business_timezone": business_timezone,
        "evaluated_at": now,
        "lookback_days": lookback_days,
        "period_start": period_start,
        "period_end": period_end,
        "minimum_history_days": MINIMUM_HISTORY_DAYS,
        "recommended_history_days": RECOMMENDED_HISTORY_DAYS,
        "sales_coverage": coverage,
        "availability_summary": availability_summary,
        "sales_transaction_count": transaction_count,
        "sales_days_with_transactions": sales_days,
        "products_with_sales": products_with_sales,
        "historical_revenue": revenue,
        "historical_units_sold": units_sold,
        "catalogue_product_count": catalogue_product_count,
        "products_with_inventory_snapshot": products_with_snapshot,
        "products_without_inventory_snapshot": products_without_snapshot,
        "latest_inventory_snapshot_date": latest_inventory_date,
        "stale_inventory_product_count": stale_inventory_products,
        "products_missing_supplier_lead_time": missing_lead_time,
        "products_missing_reorder_level": missing_reorder_level,
        "revenue_forecast_ready": revenue_ready,
        "observed_product_sales_forecast_ready": (
            observed_product_sales_ready
        ),
        "stockout_adjusted_demand_ready": (
            stockout_adjusted_demand_ready
        ),
        "reorder_recommendations_ready": reorder_ready,
        "blockers": blockers,
        "capability_limitations": capability_limitations,
        "warnings": warnings,
    }
