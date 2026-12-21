"""Upgrade 7 — Multi-Store & Organization Management Service."""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Business,
    BusinessMembership,
    CustomerTransaction,
    Store,
    StoreInventorySnapshot,
)
from app.services.audit import record_audit_event


def list_stores(db: Session, *, business_id: uuid.UUID) -> list[Store]:
    return list(
        db.execute(
            select(Store).where(Store.business_id == business_id).order_by(Store.is_primary.desc(), Store.name.asc())
        ).scalars().all()
    )


def create_store(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    code: str,
    name: str,
    store_type: str = "physical",
    address: str | None = None,
    city: str | None = None,
    region: str | None = None,
    country_code: str = "IN",
    timezone_str: str = "Asia/Kolkata",
    currency_code: str = "INR",
    latitude: Decimal | None = None,
    longitude: Decimal | None = None,
    is_primary: bool = False,
    settings_json: dict | None = None,
) -> Store:
    store = Store(
        business_id=business_id,
        code=code.strip().upper(),
        name=name.strip(),
        store_type=store_type,
        address=address,
        city=city,
        region=region,
        country_code=country_code.upper()[:2],
        timezone=timezone_str,
        currency_code=currency_code.upper()[:3],
        latitude=latitude,
        longitude=longitude,
        is_primary=is_primary,
        settings_json=settings_json or {},
    )
    db.add(store)
    db.flush()
    record_audit_event(
        db,
        business_id=business_id,
        user_id=user_id,
        action="store.created",
        resource_type="store",
        resource_id=str(store.id),
        summary=f"Created store branch '{store.name}' ({store.code}).",
    )
    db.commit()
    db.refresh(store)
    return store


def upsert_store_inventory(
    db: Session,
    *,
    business_id: uuid.UUID,
    store_id: uuid.UUID,
    sku: str,
    snapshot_date: date,
    quantity_on_hand: Decimal,
    reserved_quantity: Decimal = Decimal("0"),
    incoming_quantity: Decimal = Decimal("0"),
    wastage_quantity: Decimal = Decimal("0"),
    reorder_level: Decimal | None = None,
    unit_cost: Decimal | None = None,
    batch_number: str | None = None,
    lot_number: str | None = None,
    expiry_date: date | None = None,
    source: str = "manual",
) -> StoreInventorySnapshot:
    store = db.execute(
        select(Store).where(Store.id == store_id, Store.business_id == business_id)
    ).scalar_one_or_none()
    if store is None:
        raise LookupError("Store not found.")
    snap = StoreInventorySnapshot(
        business_id=business_id,
        store_id=store_id,
        sku=sku.strip(),
        snapshot_date=snapshot_date,
        quantity_on_hand=quantity_on_hand,
        reserved_quantity=reserved_quantity,
        incoming_quantity=incoming_quantity,
        wastage_quantity=wastage_quantity,
        reorder_level=reorder_level,
        unit_cost=unit_cost,
        batch_number=batch_number,
        lot_number=lot_number,
        expiry_date=expiry_date,
        source=source,
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return snap


def get_branch_comparison(db: Session, *, business_id: uuid.UUID, lookback_days: int = 30) -> dict:
    """Consolidated organization analytics & branch comparison."""
    business = db.get(Business, business_id)
    stores = list_stores(db, business_id=business_id)
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    branches = []
    total_units = Decimal("0")
    total_value = Decimal("0")
    total_tx_rev = Decimal("0")

    for st in stores:
        inv_rows = db.execute(
            select(
                func.count(func.distinct(StoreInventorySnapshot.sku)).label("skus"),
                func.coalesce(func.sum(StoreInventorySnapshot.quantity_on_hand), 0).label("units"),
                func.coalesce(func.sum(StoreInventorySnapshot.reserved_quantity), 0).label("reserved"),
                func.coalesce(func.sum(StoreInventorySnapshot.wastage_quantity), 0).label("wastage"),
            ).where(
                StoreInventorySnapshot.business_id == business_id,
                StoreInventorySnapshot.store_id == st.id,
            )
        ).one()

        tx_rows = db.execute(
            select(
                func.count(CustomerTransaction.id).label("tx_count"),
                func.coalesce(func.sum(CustomerTransaction.net_amount), 0).label("rev"),
            ).where(
                CustomerTransaction.business_id == business_id,
                CustomerTransaction.store_id == st.id,
                CustomerTransaction.transaction_date >= cutoff,
                CustomerTransaction.is_return.is_(False),
            )
        ).one()

        units = Decimal(inv_rows.units or 0)
        rev = Decimal(tx_rows.rev or 0)
        total_units += units
        total_tx_rev += rev

        branches.append({
            "store_id": str(st.id),
            "code": st.code,
            "name": st.name,
            "store_type": st.store_type,
            "city": st.city,
            "is_primary": st.is_primary,
            "is_active": st.is_active,
            "tracked_skus": int(inv_rows.skus or 0),
            "inventory_units": str(units),
            "reserved_units": str(Decimal(inv_rows.reserved or 0)),
            "wastage_units": str(Decimal(inv_rows.wastage or 0)),
            "attributed_transactions": int(tx_rows.tx_count or 0),
            "attributed_revenue": str(rev),
        })

    members_count = int(
        db.execute(
            select(func.count(BusinessMembership.id)).where(
                BusinessMembership.business_id == business_id,
                BusinessMembership.is_active.is_(True),
            )
        ).scalar_one() or 0
    )

    return {
        "business_id": str(business_id),
        "organization_name": business.name if business else "Organization",
        "lookback_days": lookback_days,
        "store_count": len(stores),
        "active_member_count": members_count,
        "consolidated_inventory_units": str(total_units),
        "consolidated_attributed_revenue": str(total_tx_rev),
        "branches": branches,
    }
