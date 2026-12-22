from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class InventoryProductRead(BaseModel):
    sku: str
    product_name: str
    category: str | None
    snapshot_date: date
    quantity_on_hand: Decimal
    reorder_level: Decimal | None
    unit_cost: Decimal | None
    unit_cost_source: Literal[
        "snapshot",
        "product_catalog",
    ] | None
    inventory_value: Decimal | None
    stock_status: Literal[
        "out_of_stock",
        "low_stock",
        "reorder_level_unset",
        "healthy",
    ]


class InventorySummaryRead(BaseModel):
    business_id: UUID
    latest_snapshot_date: date | None
    oldest_snapshot_date: date | None
    product_count: int
    products_without_snapshot: int
    total_units: Decimal | None
    low_stock_count: int | None
    out_of_stock_count: int | None
    reorder_level_unset_count: int | None
    total_inventory_value: Decimal | None
    unvalued_product_count: int | None
    products_truncated: bool
    products: list[InventoryProductRead]
    inventory_safety: dict[str, str]
    observations: list[dict]
