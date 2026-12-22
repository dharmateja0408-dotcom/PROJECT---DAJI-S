from decimal import Decimal

from sqlalchemy import and_, case, exists, func, select
from sqlalchemy.orm import Session

from app.db.models import InventorySnapshot, Product
from app.services.inventory_safety import inventory_observations, inventory_safety_status


ZERO = Decimal("0.000")


def get_inventory_summary(
    db: Session,
    *,
    business_id,
    product_limit: int = 50,
) -> dict:
    """
    Calculate current inventory using the latest snapshot per SKU.

    Snapshot values take precedence over product-catalog defaults.
    Historical snapshots are never added together.
    """

    # Existing snapshots cannot establish current stock. Keep metadata and
    # observations available without deriving stock or reorder signals.
    safety = inventory_safety_status()
    if safety["status"] != "verified":
        dates = db.execute(select(
            func.min(InventorySnapshot.snapshot_date),
            func.max(InventorySnapshot.snapshot_date),
            func.count(func.distinct(InventorySnapshot.sku)),
        ).where(InventorySnapshot.business_id == business_id)).one()
        has_inventory = select(InventorySnapshot.id).where(
            InventorySnapshot.business_id == Product.business_id,
            InventorySnapshot.sku == Product.sku,
        ).exists()
        missing = db.scalar(select(func.count(Product.id)).where(
            Product.business_id == business_id, ~has_inventory,
        ))
        return {
            "business_id": business_id, "inventory_safety": safety,
            "latest_snapshot_date": dates[1], "oldest_snapshot_date": dates[0],
            "product_count": dates[2], "products_without_snapshot": missing,
            "total_units": None, "low_stock_count": None, "out_of_stock_count": None,
            "reorder_level_unset_count": None, "total_inventory_value": None,
            "unvalued_product_count": None, "products_truncated": False, "products": [],
            "observations": inventory_observations(db, business_id),
        }

    ranked_snapshots = (
        select(
            InventorySnapshot.id.label("snapshot_id"),
            func.row_number()
            .over(
                partition_by=(
                    InventorySnapshot.business_id,
                    InventorySnapshot.sku,
                ),
                order_by=(
                    InventorySnapshot.snapshot_date.desc(),
                    InventorySnapshot.created_at.desc(),
                    InventorySnapshot.id.desc(),
                ),
            )
            .label("snapshot_rank"),
        )
        .where(InventorySnapshot.business_id == business_id)
        .subquery()
    )

    # Only the latest inventory snapshot for each product is included.
    latest_inventory = (
        select(
            InventorySnapshot.sku.label("sku"),
            Product.product_name.label("product_name"),
            Product.category.label("category"),
            InventorySnapshot.snapshot_date.label("snapshot_date"),
            InventorySnapshot.quantity_on_hand.label("quantity_on_hand"),
            func.coalesce(
                InventorySnapshot.reorder_level,
                Product.reorder_level,
            ).label("reorder_level"),
            func.coalesce(
                InventorySnapshot.unit_cost,
                Product.cost_price,
            ).label("unit_cost"),
            case(
                (InventorySnapshot.unit_cost.is_not(None), "snapshot"),
                (Product.cost_price.is_not(None), "product_catalog"),
                else_=None,
            ).label("unit_cost_source"),
        )
        .join(
            ranked_snapshots,
            InventorySnapshot.id == ranked_snapshots.c.snapshot_id,
        )
        .join(
            Product,
            and_(
                Product.business_id == InventorySnapshot.business_id,
                Product.sku == InventorySnapshot.sku,
            ),
        )
        .where(ranked_snapshots.c.snapshot_rank == 1)
        .cte("latest_inventory")
    )

    low_stock_condition = and_(
        latest_inventory.c.quantity_on_hand > 0,
        latest_inventory.c.reorder_level.is_not(None),
        latest_inventory.c.quantity_on_hand
        <= latest_inventory.c.reorder_level,
    )

    out_of_stock_condition = (
        latest_inventory.c.quantity_on_hand == 0
    )

    reorder_unset_condition = (
        latest_inventory.c.reorder_level.is_(None)
    )

    unvalued_condition = latest_inventory.c.unit_cost.is_(None)

    # Summary calculations are based on latest snapshots only.
    totals_statement = select(
        func.count(latest_inventory.c.sku).label("product_count"),
        func.coalesce(
            func.sum(latest_inventory.c.quantity_on_hand),
            ZERO,
        ).label("total_units"),
        func.coalesce(
            func.sum(case((low_stock_condition, 1), else_=0)),
            0,
        ).label("low_stock_count"),
        func.coalesce(
            func.sum(case((out_of_stock_condition, 1), else_=0)),
            0,
        ).label("out_of_stock_count"),
        func.coalesce(
            func.sum(case((reorder_unset_condition, 1), else_=0)),
            0,
        ).label("reorder_level_unset_count"),
        func.coalesce(
            func.sum(case((unvalued_condition, 1), else_=0)),
            0,
        ).label("unvalued_product_count"),
        func.coalesce(
            func.sum(
                case(
                    (
                        latest_inventory.c.unit_cost.is_not(None),
                        latest_inventory.c.quantity_on_hand
                        * latest_inventory.c.unit_cost,
                    ),
                    else_=ZERO,
                )
            ),
            ZERO,
        ).label("total_inventory_value"),
        func.max(latest_inventory.c.snapshot_date).label(
            "latest_snapshot_date"
        ),
        func.min(latest_inventory.c.snapshot_date).label(
            "oldest_snapshot_date"
        ),
    )

    totals = db.execute(totals_statement).one()

    # Products in the catalogue without any inventory history.
    has_inventory = (
        select(InventorySnapshot.id)
        .where(
            InventorySnapshot.business_id == Product.business_id,
            InventorySnapshot.sku == Product.sku,
        )
        .exists()
    )

    missing_inventory_statement = select(
        func.count(Product.id)
    ).where(
        Product.business_id == business_id,
        ~has_inventory,
    )

    products_without_snapshot = db.scalar(
        missing_inventory_statement
    ) or 0

    # Out-of-stock first, followed by low-stock products.
    stock_priority = case(
        (out_of_stock_condition, 0),
        (low_stock_condition, 1),
        (reorder_unset_condition, 2),
        else_=3,
    )

    products_statement = (
        select(latest_inventory)
        .order_by(
            stock_priority.asc(),
            latest_inventory.c.quantity_on_hand.asc(),
            latest_inventory.c.product_name.asc(),
        )
        .limit(product_limit)
    )

    product_rows = db.execute(products_statement).mappings().all()

    products = []

    for row in product_rows:
        quantity = Decimal(row["quantity_on_hand"])
        reorder_level = (
            Decimal(row["reorder_level"])
            if row["reorder_level"] is not None
            else None
        )
        unit_cost = (
            Decimal(row["unit_cost"])
            if row["unit_cost"] is not None
            else None
        )

        if quantity == 0:
            stock_status = "out_of_stock"
        elif reorder_level is None:
            stock_status = "reorder_level_unset"
        elif quantity <= reorder_level:
            stock_status = "low_stock"
        else:
            stock_status = "healthy"

        inventory_value = (
            quantity * unit_cost
            if unit_cost is not None
            else None
        )

        products.append(
            {
                "sku": row["sku"],
                "product_name": row["product_name"],
                "category": row["category"],
                "snapshot_date": row["snapshot_date"],
                "quantity_on_hand": quantity,
                "reorder_level": reorder_level,
                "unit_cost": unit_cost,
                "unit_cost_source": row["unit_cost_source"],
                "inventory_value": inventory_value,
                "stock_status": stock_status,
            }
        )

    product_count = int(totals.product_count or 0)

    return {
        "business_id": business_id,
        "latest_snapshot_date": totals.latest_snapshot_date,
        "oldest_snapshot_date": totals.oldest_snapshot_date,
        "product_count": product_count,
        "products_without_snapshot": int(products_without_snapshot),
        "total_units": Decimal(totals.total_units or ZERO),
        "low_stock_count": int(totals.low_stock_count or 0),
        "out_of_stock_count": int(totals.out_of_stock_count or 0),
        "reorder_level_unset_count": int(
            totals.reorder_level_unset_count or 0
        ),
        "total_inventory_value": Decimal(
            totals.total_inventory_value or ZERO
        ),
        "unvalued_product_count": int(
            totals.unvalued_product_count or 0
        ),
        "products_truncated": product_count > product_limit,
        "products": products,
    }
