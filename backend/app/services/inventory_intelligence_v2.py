"""Upgrade 2 — Advanced Retail Inventory Intelligence Engine.

Calculates stockout risk, overstock, expiry risk, dead stock, slow-moving items,
inventory turnover, days of inventory, reorder point, safety stock, smart
replenishment recommendations, ageing, wastage, and financial impact.
Never generates reorder quantities when historical demand evidence is missing.
"""

import math
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP

from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    InventoryMovement,
    InventorySnapshot,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    SalesLineItem,
    StoreInventorySnapshot,
    Supplier,
)


from app.services.inventory_safety import inventory_observations, inventory_safety_status


ZERO = Decimal("0")


def _q2(val: Decimal | float | int) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q3(val: Decimal | float | int) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def order_quantity(quantity: Decimal, unit: str) -> Decimal:
    quantity = max(ZERO, quantity)
    if unit.strip().casefold() in {"each", "ea", "unit", "units", "piece", "pieces", "pc", "pcs", "box", "boxes"}:
        return quantity.to_integral_value(rounding=ROUND_CEILING)
    return _q3(quantity)


def get_advanced_inventory_intelligence(
    db: Session,
    *,
    business_id: uuid.UUID,
    lookback_days: int = 30,
    expiry_warning_days: int = 30,
    dead_stock_days: int = 60,
    overstock_doi_threshold: int = 90,
    service_level_z: float = 1.65,  # ~95% service level
) -> dict:
    """Compute deep inventory health, risks, valuation, and smart replenishment."""
    today = datetime.now(timezone.utc).date()
    demand_start = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    dead_stock_cutoff = datetime.now(timezone.utc) - timedelta(days=dead_stock_days)

    products = db.execute(
        select(Product).where(Product.business_id == business_id).order_by(Product.sku.asc())
    ).scalars().all()

    safety = inventory_safety_status()
    if safety["status"] != "verified":
        # Never sum observations or infer availability from unlinked PO and
        # reservation fields. Null distinguishes unknown from a measured zero.
        unknown_fields = (
            "tracked_sku_count", "total_units_on_hand", "total_available_units",
            "total_reserved_units", "total_incoming_units", "total_inventory_value",
            "unvalued_sku_count", "out_of_stock_count", "stockout_risk_count",
            "overstock_count", "slow_moving_count", "dead_stock_count",
            "near_expiry_count", "expired_count", "total_wastage_units",
            "total_wastage_value", "recommended_replenishment_cost",
            "average_inventory_turnover",
        )
        return {
            "as_of_date": today.isoformat(), "lookback_days": lookback_days,
            "data_quality": "unverified", "inventory_safety": safety,
            "summary": {"catalogue_sku_count": len(products), **dict.fromkeys(unknown_fields)},
            "items": [], "replenishment_plan": [], "expiry_risks": [],
            "ageing_buckets": {}, "limitations": [safety["reason"]],
            "observations": inventory_observations(db, business_id),
        }

    if not products:
        return {
            "as_of_date": today.isoformat(),
            "lookback_days": lookback_days,
            "data_quality": "no_catalogue",
            "summary": {
                "catalogue_sku_count": 0,
                "tracked_sku_count": 0,
                "total_units_on_hand": "0.000",
                "total_available_units": "0.000",
                "total_reserved_units": "0.000",
                "total_incoming_units": "0.000",
                "total_inventory_value": "0.00",
                "unvalued_sku_count": 0,
                "out_of_stock_count": 0,
                "stockout_risk_count": 0,
                "overstock_count": 0,
                "slow_moving_count": 0,
                "dead_stock_count": 0,
                "near_expiry_count": 0,
                "expired_count": 0,
                "total_wastage_units": "0.000",
                "total_wastage_value": "0.00",
                "recommended_replenishment_cost": "0.00",
                "average_inventory_turnover": None,
            },
            "items": [],
            "replenishment_plan": [],
            "expiry_risks": [],
            "ageing_buckets": {"0_30_days": 0, "31_60_days": 0, "61_90_days": 0, "over_90_days": 0},
            "limitations": ["No products exist in the business catalogue yet."],
        }

    # Latest base inventory snapshot per SKU
    ranked_base = (
        select(
            InventorySnapshot.id.label("id"),
            func.row_number().over(
                partition_by=InventorySnapshot.sku,
                order_by=(
                    InventorySnapshot.snapshot_date.desc(),
                    InventorySnapshot.created_at.desc(),
                ),
            ).label("rn"),
        )
        .where(InventorySnapshot.business_id == business_id)
        .subquery()
    )
    base_snaps = {
        row.sku: row
        for row in db.execute(
            select(InventorySnapshot).join(ranked_base, InventorySnapshot.id == ranked_base.c.id).where(ranked_base.c.rn == 1)
        ).scalars().all()
    }

    # Latest store-level inventory aggregates (reserved, incoming, expiry)
    store_snaps = db.execute(
        select(StoreInventorySnapshot).where(StoreInventorySnapshot.business_id == business_id)
    ).scalars().all()
    store_agg: dict[str, dict] = {}
    expiry_risks: list[dict] = []
    for ss in store_snaps:
        bucket = store_agg.setdefault(ss.sku, {"reserved": ZERO, "incoming": ZERO, "wastage": ZERO, "batches": []})
        bucket["reserved"] += Decimal(ss.reserved_quantity or 0)
        bucket["incoming"] += Decimal(ss.incoming_quantity or 0)
        bucket["wastage"] += Decimal(ss.wastage_quantity or 0)
        if ss.expiry_date is not None:
            days_to_expiry = (ss.expiry_date - today).days
            if days_to_expiry <= expiry_warning_days:
                unit_cost = ss.unit_cost
                val = _q2(Decimal(ss.quantity_on_hand) * Decimal(unit_cost)) if unit_cost is not None else None
                expiry_risks.append({
                    "sku": ss.sku,
                    "batch_number": ss.batch_number,
                    "lot_number": ss.lot_number,
                    "expiry_date": ss.expiry_date.isoformat(),
                    "days_to_expiry": days_to_expiry,
                    "quantity": str(_q3(ss.quantity_on_hand)),
                    "status": "expired" if days_to_expiry < 0 else "near_expiry",
                    "estimated_value_at_risk": str(val) if val is not None else None,
                })

    # Incoming PO quantities
    po_rows = db.execute(
        select(
            PurchaseOrderItem.sku,
            func.sum(PurchaseOrderItem.ordered_quantity - PurchaseOrderItem.received_quantity).label("incoming"),
        )
        .join(PurchaseOrder, PurchaseOrderItem.purchase_order_id == PurchaseOrder.id)
        .where(
            PurchaseOrder.business_id == business_id,
            PurchaseOrder.status.in_(("ordered", "partially_received")),
        )
        .group_by(PurchaseOrderItem.sku)
    ).all()
    po_incoming = {r.sku: max(ZERO, Decimal(r.incoming or 0)) for r in po_rows}

    # Sales velocity & std dev in lookback window
    day_expr = func.date_trunc("day", SalesLineItem.transaction_date).label("day")
    sales_daily_rows = db.execute(
        select(
            SalesLineItem.sku,
            day_expr,
            func.sum(SalesLineItem.quantity).label("qty"),
            func.sum(SalesLineItem.net_amount).label("rev"),
        )
        .where(
            SalesLineItem.business_id == business_id,
            SalesLineItem.transaction_date >= demand_start,
        )
        .group_by(SalesLineItem.sku, day_expr)
    ).all()

    sku_daily_qty: dict[str, list[float]] = {}
    sku_rev: dict[str, Decimal] = {}
    for row in sales_daily_rows:
        sku_daily_qty.setdefault(row.sku, []).append(float(row.qty or 0))
        sku_rev[row.sku] = sku_rev.get(row.sku, ZERO) + Decimal(row.rev or 0)

    # Last sale date per SKU (for dead stock & ageing)
    last_sale_rows = dict(
        db.execute(
            select(SalesLineItem.sku, func.max(SalesLineItem.transaction_date))
            .where(SalesLineItem.business_id == business_id)
            .group_by(SalesLineItem.sku)
        ).all()
    )

    # Wastage movements
    wastage_rows = db.execute(
        select(
            InventoryMovement.sku,
            func.sum(func.abs(InventoryMovement.quantity_delta)).label("wqty"),
        )
        .where(
            InventoryMovement.business_id == business_id,
            InventoryMovement.movement_type.in_(("wastage", "expiry")),
        )
        .group_by(InventoryMovement.sku)
    ).all()
    wastage_by_sku = {r.sku: Decimal(r.wqty or 0) for r in wastage_rows}

    items: list[dict] = []
    replenishment_plan: list[dict] = []
    ageing = {"0_30_days": 0, "31_60_days": 0, "61_90_days": 0, "over_90_days": 0}

    total_on_hand = ZERO
    total_available = ZERO
    total_reserved = ZERO
    total_incoming = ZERO
    total_val = ZERO
    unvalued = 0
    oos_count = 0
    stockout_risk_count = 0
    overstock_count = 0
    slow_count = 0
    dead_count = 0
    total_wastage_units = ZERO
    total_wastage_value = ZERO
    total_replenish_cost = ZERO
    turnover_samples: list[float] = []

    for prod in products:
        snap = base_snaps.get(prod.sku)
        s_extra = store_agg.get(prod.sku, {"reserved": ZERO, "incoming": ZERO, "wastage": ZERO})
        on_hand = Decimal(snap.quantity_on_hand) if snap is not None else None
        reserved = s_extra["reserved"]
        incoming = s_extra["incoming"] + po_incoming.get(prod.sku, ZERO)
        available = max(ZERO, on_hand - reserved) if on_hand is not None else None
        unit_cost = (
            snap.unit_cost if (snap is not None and snap.unit_cost is not None) else prod.cost_price
        )
        reorder_level = (
            snap.reorder_level if (snap is not None and snap.reorder_level is not None) else prod.reorder_level
        )
        lead_time = prod.supplier_lead_time_days if prod.supplier_lead_time_days is not None else 7
        lead_time_source = "product_catalog" if prod.supplier_lead_time_days is not None else "default_7_days_assumption"

        # Demand metrics
        daily_list = sku_daily_qty.get(prod.sku, [])
        observed_sale_days = len(daily_list)
        total_sold = sum(daily_list)
        avg_daily_demand = total_sold / lookback_days if lookback_days > 0 else 0.0
        # Pad zero-sale days for std dev across lookback window
        if observed_sale_days > 0:
            padded = daily_list + [0.0] * max(0, lookback_days - observed_sale_days)
            variance = sum((x - avg_daily_demand) ** 2 for x in padded) / len(padded)
            std_daily = math.sqrt(variance)
        else:
            std_daily = 0.0

        # Ageing from last sale
        last_sale = last_sale_rows.get(prod.sku)
        days_since_last_sale = (
            (datetime.now(timezone.utc) - last_sale).days if last_sale is not None else None
        )
        if days_since_last_sale is not None:
            if days_since_last_sale <= 30:
                ageing["0_30_days"] += 1
            elif days_since_last_sale <= 60:
                ageing["31_60_days"] += 1
            elif days_since_last_sale <= 90:
                ageing["61_90_days"] += 1
            else:
                ageing["over_90_days"] += 1

        # Inventory valuation
        inv_value = _q2(on_hand * unit_cost) if (on_hand is not None and unit_cost is not None) else None
        if on_hand is not None:
            total_on_hand += on_hand
            total_available += available or ZERO
            total_reserved += reserved
            total_incoming += incoming
            if inv_value is not None:
                total_val += inv_value
            else:
                unvalued += 1

        # Days of Inventory (DOI) & Turnover
        doi = round(float(available) / avg_daily_demand, 1) if (available is not None and avg_daily_demand > 0) else None
        annualized_units = avg_daily_demand * 365.0
        turnover = round(annualized_units / float(on_hand), 2) if (on_hand is not None and on_hand > 0 and avg_daily_demand > 0) else None
        if turnover is not None:
            turnover_samples.append(turnover)

        # Safety stock & dynamic reorder point
        has_demand_evidence = observed_sale_days >= 3 and avg_daily_demand > 0
        safety_stock = (
            Decimal(str(round(service_level_z * std_daily * math.sqrt(max(lead_time, 1)), 2)))
            if has_demand_evidence
            else None
        )
        calculated_rop = (
            _q3(Decimal(str(avg_daily_demand * lead_time)) + (safety_stock or ZERO))
            if has_demand_evidence
            else None
        )
        effective_rop = calculated_rop if calculated_rop is not None else reorder_level

        # Risk classification
        flags: list[str] = []
        risk_level = "healthy"
        if on_hand is None:
            flags.append("no_snapshot")
            risk_level = "unknown"
        elif on_hand == 0:
            flags.append("out_of_stock")
            risk_level = "critical"
            oos_count += 1
        elif doi is not None and doi <= lead_time:
            flags.append("stockout_risk")
            risk_level = "high"
            stockout_risk_count += 1
        elif effective_rop is not None and available is not None and available <= effective_rop:
            flags.append("below_reorder_point")
            risk_level = "high"
            stockout_risk_count += 1

        if on_hand is not None and on_hand > 0:
            if last_sale is None or (days_since_last_sale is not None and days_since_last_sale >= dead_stock_days):
                flags.append("dead_stock")
                dead_count += 1
                if risk_level == "healthy":
                    risk_level = "medium"
            elif doi is not None and doi > overstock_doi_threshold:
                flags.append("overstock")
                overstock_count += 1
                if risk_level == "healthy":
                    risk_level = "medium"
            elif observed_sale_days <= 2 and avg_daily_demand > 0:
                flags.append("slow_moving")
                slow_count += 1

        # Wastage
        w_qty = wastage_by_sku.get(prod.sku, ZERO) + s_extra["wastage"]
        total_wastage_units += w_qty
        if unit_cost is not None:
            total_wastage_value += _q2(w_qty * unit_cost)

        # Smart replenishment (STRICT zero-hallucination guard!)
        depletion_date = (today + timedelta(days=int(doi))).isoformat() if doi is not None else None
        recommended_order_qty = ZERO
        estimated_order_cost = None
        replenish_explanation = None
        replenish_eligible = False

        if on_hand is not None and has_demand_evidence:
            target_cover_days = lead_time + 14  # cover lead time + 2 weeks cycle stock
            target_stock = Decimal(str(avg_daily_demand * target_cover_days)) + (safety_stock or ZERO)
            projected_stock = (available or ZERO) + incoming
            if projected_stock < (calculated_rop or ZERO) or on_hand == 0:
                recommended_order_qty = order_quantity(target_stock - projected_stock, prod.unit)
                replenish_eligible = recommended_order_qty > 0
                if unit_cost is not None and replenish_eligible:
                    estimated_order_cost = _q2(recommended_order_qty * unit_cost)
                    total_replenish_cost += estimated_order_cost
                replenish_explanation = (
                    f"Available ({_q3(available or ZERO)}) + incoming ({_q3(incoming)}) is below "
                    f"calculated reorder threshold ({calculated_rop}) based on {observed_sale_days} sale days "
                    f"(avg {avg_daily_demand:.2f} units/day, {lead_time}d lead time via {lead_time_source})."
                )
                if unit_cost is None and replenish_eligible:
                    replenish_explanation += " Estimated cost is unavailable because unit cost is missing."
        elif on_hand is not None and on_hand == 0 and not has_demand_evidence:
            replenish_explanation = (
                "Product is out of stock, but automated reorder quantity is withheld because "
                f"fewer than 3 active sales days exist in the last {lookback_days} days."
            )

        item_record = {
            "sku": prod.sku,
            "product_name": prod.product_name,
            "unit": prod.unit,
            "category": prod.category,
            "snapshot_date": snap.snapshot_date.isoformat() if snap else None,
            "quantity_on_hand": str(_q3(on_hand)) if on_hand is not None else None,
            "reserved_quantity": str(_q3(reserved)),
            "available_quantity": str(_q3(available)) if available is not None else None,
            "incoming_quantity": str(_q3(incoming)),
            "unit_cost": str(_q2(unit_cost)) if unit_cost is not None else None,
            "selling_price": str(_q2(prod.selling_price)),
            "inventory_value": str(inv_value) if inv_value is not None else None,
            "avg_daily_demand": round(avg_daily_demand, 3),
            "demand_days_observed": observed_sale_days,
            "days_of_inventory": doi,
            "turnover_rate_annual": turnover,
            "supplier_lead_time_days": lead_time,
            "lead_time_source": lead_time_source,
            "safety_stock": str(safety_stock) if safety_stock is not None else None,
            "reorder_point": str(effective_rop) if effective_rop is not None else None,
            "expected_depletion_date": depletion_date,
            "days_since_last_sale": days_since_last_sale,
            "wastage_units": str(_q3(w_qty)),
            "risk_level": risk_level,
            "flags": flags,
        }
        items.append(item_record)

        if replenish_eligible or (on_hand == 0 and not has_demand_evidence):
            replenishment_plan.append({
                "sku": prod.sku,
                "product_name": prod.product_name,
                "unit": prod.unit,
                "current_quantity": str(_q3(on_hand or ZERO)),
                "incoming_quantity": str(_q3(incoming)),
                "expected_daily_demand": round(avg_daily_demand, 3),
                "expected_depletion_date": depletion_date,
                "supplier_lead_time_days": lead_time,
                "lead_time_source": lead_time_source,
                "safety_stock": str(safety_stock) if safety_stock is not None else None,
                "reorder_threshold": str(calculated_rop) if calculated_rop is not None else None,
                "recommended_order_quantity": str(recommended_order_qty) if replenish_eligible else None,
                "estimated_order_cost": str(estimated_order_cost) if estimated_order_cost is not None else None,
                "financial_impact": (
                    f"Protects approx. ₹{_q2(Decimal(str(avg_daily_demand * lead_time)) * prod.selling_price):,.2f} in lead-time revenue."
                    if replenish_eligible
                    else "Insufficient demand evidence to estimate financial impact."
                ),
                "eligible_for_auto_quantity": replenish_eligible,
                "explanation": replenish_explanation,
            })

    limitations: list[str] = []
    if unvalued > 0:
        limitations.append(f"{unvalued} tracked SKU(s) lack cost_price/unit_cost; valuation excludes them.")
    missing_snaps = sum(1 for p in products if p.sku not in base_snaps)
    if missing_snaps > 0:
        limitations.append(f"{missing_snaps} catalogue SKU(s) have no inventory snapshot.")
    if not store_snaps:
        limitations.append("No batch/lot/expiry records imported yet; expiry-risk alerts require store/batch inventory data.")
    if not sales_daily_rows:
        limitations.append(f"No sales recorded in the last {lookback_days} days; dynamic safety stock and reorder quantities are withheld.")

    avg_turnover = round(sum(turnover_samples) / len(turnover_samples), 2) if turnover_samples else None
    expired_count = sum(1 for e in expiry_risks if e["status"] == "expired")
    near_expiry_count = sum(1 for e in expiry_risks if e["status"] == "near_expiry")

    return {
        "as_of_date": today.isoformat(),
        "lookback_days": lookback_days,
        "data_quality": "complete" if (missing_snaps == 0 and unvalued == 0 and bool(sales_daily_rows)) else "partial",
        "summary": {
            "catalogue_sku_count": len(products),
            "tracked_sku_count": len(base_snaps),
            "total_units_on_hand": str(_q3(total_on_hand)),
            "total_available_units": str(_q3(total_available)),
            "total_reserved_units": str(_q3(total_reserved)),
            "total_incoming_units": str(_q3(total_incoming)),
            "total_inventory_value": str(_q2(total_val)),
            "unvalued_sku_count": unvalued,
            "out_of_stock_count": oos_count,
            "stockout_risk_count": stockout_risk_count,
            "overstock_count": overstock_count,
            "slow_moving_count": slow_count,
            "dead_stock_count": dead_count,
            "near_expiry_count": near_expiry_count,
            "expired_count": expired_count,
            "total_wastage_units": str(_q3(total_wastage_units)),
            "total_wastage_value": str(_q2(total_wastage_value)),
            "recommended_replenishment_cost": str(_q2(total_replenish_cost)),
            "average_inventory_turnover": avg_turnover,
        },
        "items": sorted(items, key=lambda x: {"critical": 0, "high": 1, "medium": 2, "unknown": 3, "healthy": 4}[x["risk_level"]]),
        "replenishment_plan": replenishment_plan,
        "expiry_risks": sorted(expiry_risks, key=lambda x: x["days_to_expiry"]),
        "ageing_buckets": ageing,
        "limitations": limitations,
    }


def record_inventory_movement(
    db: Session,
    *,
    business_id: uuid.UUID,
    sku: str,
    movement_type: str,
    quantity_delta: Decimal,
    store_id: uuid.UUID | None = None,
    unit_cost: Decimal | None = None,
    batch_number: str | None = None,
    lot_number: str | None = None,
    expiry_date: date | None = None,
    notes: str | None = None,
) -> InventoryMovement:
    mv = InventoryMovement(
        business_id=business_id,
        store_id=store_id,
        sku=sku.strip(),
        movement_type=movement_type,
        quantity_delta=quantity_delta,
        unit_cost=unit_cost,
        batch_number=batch_number,
        lot_number=lot_number,
        expiry_date=expiry_date,
        notes=notes,
    )
    db.add(mv)
    db.commit()
    db.refresh(mv)
    return mv


def list_suppliers(db: Session, *, business_id: uuid.UUID) -> list[Supplier]:
    return list(
        db.execute(
            select(Supplier).where(Supplier.business_id == business_id).order_by(Supplier.name.asc())
        ).scalars().all()
    )


def create_supplier(
    db: Session,
    *,
    business_id: uuid.UUID,
    name: str,
    contact_email: str | None = None,
    contact_phone: str | None = None,
    default_lead_time_days: int = 7,
    notes: str | None = None,
) -> Supplier:
    s = Supplier(
        business_id=business_id,
        name=name.strip(),
        normalized_name=name.strip().lower(),
        contact_email=contact_email,
        contact_phone=contact_phone,
        default_lead_time_days=default_lead_time_days,
        notes=notes,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def list_purchase_orders(db: Session, *, business_id: uuid.UUID) -> list[dict]:
    orders = db.execute(
        select(PurchaseOrder)
        .where(PurchaseOrder.business_id == business_id)
        .order_by(desc(PurchaseOrder.created_at))
    ).scalars().all()
    result = []
    for po in orders:
        items = db.execute(
            select(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po.id)
        ).scalars().all()
        result.append({
            "id": po.id,
            "po_number": po.po_number,
            "supplier_id": po.supplier_id,
            "store_id": po.store_id,
            "status": po.status,
            "expected_delivery_date": po.expected_delivery_date,
            "received_date": po.received_date,
            "total_cost": str(_q2(po.total_cost)),
            "currency_code": po.currency_code,
            "notes": po.notes,
            "items": [
                {
                    "sku": i.sku,
                    "ordered_quantity": str(_q3(i.ordered_quantity)),
                    "received_quantity": str(_q3(i.received_quantity)),
                    "unit_cost": str(_q2(i.unit_cost)),
                }
                for i in items
            ],
            "created_at": po.created_at,
        })
    return result


def create_purchase_order(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    po_number: str,
    items: list[dict],
    supplier_id: uuid.UUID | None = None,
    store_id: uuid.UUID | None = None,
    expected_delivery_date: date | None = None,
    notes: str | None = None,
) -> dict:
    total = sum(
        (Decimal(str(it["ordered_quantity"])) * Decimal(str(it["unit_cost"])) for it in items),
        ZERO,
    )
    po = PurchaseOrder(
        business_id=business_id,
        store_id=store_id,
        supplier_id=supplier_id,
        po_number=po_number.strip(),
        status="ordered",
        expected_delivery_date=expected_delivery_date,
        total_cost=_q2(total),
        notes=notes,
        created_by_user_id=user_id,
    )
    db.add(po)
    db.flush()
    for it in items:
        db.add(PurchaseOrderItem(
            business_id=business_id,
            purchase_order_id=po.id,
            sku=str(it["sku"]).strip(),
            ordered_quantity=Decimal(str(it["ordered_quantity"])),
            unit_cost=Decimal(str(it["unit_cost"])),
        ))
    db.commit()
    db.refresh(po)
    return {"id": po.id, "po_number": po.po_number, "status": po.status, "total_cost": str(_q2(po.total_cost))}
