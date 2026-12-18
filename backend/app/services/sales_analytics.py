from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, distinct, func, select
from sqlalchemy.orm import Session

from app.db.models import Product, SalesLineItem


ZERO = Decimal("0.00")
AVERAGE_QUANTUM = Decimal("0.01")


def _date_filters(
    business_timezone: str,
    start_date: date | None,
    end_date: date | None,
):
    """
    Convert inclusive business-local date filters into UTC boundaries.

    The resulting SQL filter uses an inclusive start and exclusive end.
    """
    zone = ZoneInfo(business_timezone)
    filters = []

    if start_date is not None:
        local_start = datetime.combine(
            start_date,
            time.min,
            tzinfo=zone,
        )
        filters.append(
            SalesLineItem.transaction_date
            >= local_start.astimezone(timezone.utc)
        )

    if end_date is not None:
        exclusive_date = end_date + timedelta(days=1)
        local_end = datetime.combine(
            exclusive_date,
            time.min,
            tzinfo=zone,
        )
        filters.append(
            SalesLineItem.transaction_date
            < local_end.astimezone(timezone.utc)
        )

    return filters


def get_sales_summary(
    db: Session,
    *,
    business_id,
    business_timezone: str,
    start_date: date | None = None,
    end_date: date | None = None,
    top_products_limit: int = 5,
    recent_limit: int = 10,
) -> dict:
    filters = _date_filters(
        business_timezone,
        start_date,
        end_date,
    )

    business_filter = SalesLineItem.business_id == business_id
    scoped_filters = [business_filter, *filters]

    # Main business-level metrics.
    totals_statement = select(
        func.coalesce(
            func.sum(SalesLineItem.net_amount),
            ZERO,
        ).label("revenue"),
        func.count(
            distinct(SalesLineItem.transaction_id)
        ).label("transaction_count"),
        func.coalesce(
            func.sum(SalesLineItem.quantity),
            ZERO,
        ).label("units_sold"),
    ).where(*scoped_filters)

    totals = db.execute(totals_statement).one()

    revenue = Decimal(totals.revenue or ZERO)
    transaction_count = int(totals.transaction_count or 0)
    units_sold = Decimal(totals.units_sold or ZERO)

    average_order_value = (
        (revenue / transaction_count).quantize(
            AVERAGE_QUANTUM,
            rounding=ROUND_HALF_UP,
        )
        if transaction_count
        else ZERO
    )

    # Daily revenue grouped using the business-local calendar date.
    local_sale_date = cast(
        func.timezone(
            business_timezone,
            SalesLineItem.transaction_date,
        ),
        Date,
    ).label("sale_date")

    daily_statement = (
        select(
            local_sale_date,
            func.coalesce(
                func.sum(SalesLineItem.net_amount),
                ZERO,
            ).label("revenue"),
            func.count(SalesLineItem.id).label("line_count"),
        )
        .where(*scoped_filters)
        .group_by(local_sale_date)
        .order_by(local_sale_date.asc())
    )

    daily_sales = [
        {
            "sale_date": row.sale_date,
            "revenue": Decimal(row.revenue or ZERO),
            "line_count": int(row.line_count),
        }
        for row in db.execute(daily_statement).all()
    ]

    # Product performance must join on both business_id and SKU.
    product_statement = (
        select(
            SalesLineItem.sku,
            Product.product_name,
            Product.category,
            func.coalesce(
                func.sum(SalesLineItem.quantity),
                ZERO,
            ).label("units_sold"),
            func.coalesce(
                func.sum(SalesLineItem.net_amount),
                ZERO,
            ).label("revenue"),
            func.count(SalesLineItem.id).label("line_count"),
        )
        .join(
            Product,
            (Product.business_id == SalesLineItem.business_id)
            & (Product.sku == SalesLineItem.sku),
        )
        .where(*scoped_filters)
        .group_by(
            SalesLineItem.sku,
            Product.product_name,
            Product.category,
        )
        .order_by(
            func.sum(SalesLineItem.net_amount).desc(),
            func.sum(SalesLineItem.quantity).desc(),
            SalesLineItem.sku.asc(),
        )
        .limit(top_products_limit)
    )

    top_products = [
        {
            "sku": row.sku,
            "product_name": row.product_name,
            "category": row.category,
            "units_sold": Decimal(row.units_sold or ZERO),
            "revenue": Decimal(row.revenue or ZERO),
            "line_count": int(row.line_count),
        }
        for row in db.execute(product_statement).all()
    ]

    # One transaction can have multiple sales lines.
    recent_statement = (
        select(
            SalesLineItem.transaction_id,
            SalesLineItem.transaction_date,
            func.coalesce(
                func.sum(SalesLineItem.net_amount),
                ZERO,
            ).label("amount"),
            func.count(SalesLineItem.id).label("line_items"),
            func.coalesce(
                func.sum(SalesLineItem.quantity),
                ZERO,
            ).label("units_sold"),
        )
        .where(*scoped_filters)
        .group_by(
            SalesLineItem.transaction_id,
            SalesLineItem.transaction_date,
        )
        .order_by(
            SalesLineItem.transaction_date.desc(),
            SalesLineItem.transaction_id.asc(),
        )
        .limit(recent_limit)
    )

    recent_transactions = [
        {
            "transaction_id": row.transaction_id,
            "transaction_date": row.transaction_date,
            "amount": Decimal(row.amount or ZERO),
            "line_items": int(row.line_items),
            "units_sold": Decimal(row.units_sold or ZERO),
        }
        for row in db.execute(recent_statement).all()
    ]

    return {
        "business_id": business_id,
        "timezone": business_timezone,
        "start_date": start_date,
        "end_date": end_date,
        "total_revenue": revenue,
        "transaction_count": transaction_count,
        "average_order_value": average_order_value,
        "units_sold": units_sold,
        "daily_sales": daily_sales,
        "top_products": top_products,
        "recent_transactions": recent_transactions,
    }
