"""Fail-closed inventory outputs until source data supports reconciliation."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import InventorySnapshot, StoreInventorySnapshot


INVENTORY_REASON = (
    "Inventory data not yet verified. Snapshot completeness and supersession, "
    "lot identity, active reservations and purchase-order receipts cannot be reconciled."
)


def inventory_safety_status() -> dict:
    # Enabling calculations requires the documented data contract and a new
    # reconciliation implementation. A configuration flag cannot establish it.
    return {"status": "unverified", "reason": INVENTORY_REASON}


def inventory_observations(db: Session, business_id, limit: int = 100) -> list[dict]:
    """Return source records for inspection without treating them as current stock."""
    result = []
    for model, source in ((InventorySnapshot, "business"), (StoreInventorySnapshot, "store")):
        rows = db.scalars(
            select(model).where(model.business_id == business_id)
            .order_by(model.snapshot_date.desc(), model.created_at.desc(), model.id.desc())
            .limit(limit)
        )
        for row in rows:
            result.append({
                "id": str(row.id), "source": source, "sku": row.sku,
                "snapshot_date": row.snapshot_date.isoformat(),
                "recorded_at": row.created_at.isoformat(),
                "store_id": str(row.store_id) if source == "store" else None,
                "batch_number": row.batch_number if source == "store" else None,
                "lot_number": row.lot_number if source == "store" else None,
                "quantity_on_hand": str(row.quantity_on_hand) if row.quantity_on_hand is not None else None,
            })
    return sorted(result, key=lambda r: (r["snapshot_date"], r["recorded_at"], r["id"]), reverse=True)[:limit]


INVENTORY_ALERT_CATEGORIES = frozenset({"stockout_risk", "dead_stock", "expiry_risk"})


def is_inventory_alert(category: str) -> bool:
    return category in INVENTORY_ALERT_CATEGORIES
