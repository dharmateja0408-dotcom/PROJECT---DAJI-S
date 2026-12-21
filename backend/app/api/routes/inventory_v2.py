"""Upgrade 2 — Advanced Inventory Intelligence API Routes."""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.services.inventory_intelligence_v2 import (
    create_purchase_order,
    create_supplier,
    get_advanced_inventory_intelligence,
    list_purchase_orders,
    list_suppliers,
    record_inventory_movement,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Advanced Inventory Intelligence"])


class MovementCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    movement_type: str
    quantity_delta: Decimal
    store_id: uuid.UUID | None = None
    unit_cost: Decimal | None = Field(default=None, ge=0)
    batch_number: str | None = Field(default=None, max_length=80)
    lot_number: str | None = Field(default=None, max_length=80)
    expiry_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)


class SupplierCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    contact_email: str | None = Field(default=None, max_length=200)
    contact_phone: str | None = Field(default=None, max_length=50)
    default_lead_time_days: int = Field(default=7, ge=0, le=365)
    notes: str | None = Field(default=None, max_length=500)


class POItemInput(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    ordered_quantity: Decimal = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)


class POCreate(BaseModel):
    po_number: str = Field(min_length=2, max_length=80)
    supplier_id: uuid.UUID | None = None
    store_id: uuid.UUID | None = None
    expected_delivery_date: date | None = None
    notes: str | None = None
    items: list[POItemInput] = Field(min_length=1)


@router.get("/{business_id}/inventory/intelligence")
def read_advanced_inventory(
    business_id: uuid.UUID,
    lookback_days: int = Query(default=30, ge=7, le=365),
    expiry_warning_days: int = Query(default=30, ge=1, le=365),
    dead_stock_days: int = Query(default=60, ge=14, le=365),
    overstock_doi_threshold: int = Query(default=90, ge=30, le=730),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return get_advanced_inventory_intelligence(
        db,
        business_id=business_id,
        lookback_days=lookback_days,
        expiry_warning_days=expiry_warning_days,
        dead_stock_days=dead_stock_days,
        overstock_doi_threshold=overstock_doi_threshold,
    )


@router.post("/{business_id}/inventory/movements", status_code=status.HTTP_201_CREATED)
def create_movement_endpoint(
    business_id: uuid.UUID,
    payload: MovementCreate,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    valid = ("purchase", "sale", "return", "adjustment", "transfer_in", "transfer_out", "wastage", "expiry", "reserved", "released")
    if payload.movement_type not in valid:
        raise HTTPException(status_code=422, detail=f"movement_type must be one of {valid}")
    mv = record_inventory_movement(db, business_id=business_id, **payload.model_dump())
    return {"id": str(mv.id), "sku": mv.sku, "movement_type": mv.movement_type, "quantity_delta": str(mv.quantity_delta)}


@router.get("/{business_id}/inventory/suppliers")
def read_suppliers(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rows = list_suppliers(db, business_id=business_id)
    return {
        "suppliers": [
            {
                "id": str(s.id),
                "name": s.name,
                "contact_email": s.contact_email,
                "contact_phone": s.contact_phone,
                "default_lead_time_days": s.default_lead_time_days,
                "reliability_score": float(s.reliability_score) if s.reliability_score is not None else None,
                "is_active": s.is_active,
            }
            for s in rows
        ]
    }


@router.post("/{business_id}/inventory/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier_endpoint(
    business_id: uuid.UUID,
    payload: SupplierCreate,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    s = create_supplier(db, business_id=business_id, **payload.model_dump())
    return {"id": str(s.id), "name": s.name, "default_lead_time_days": s.default_lead_time_days}


@router.get("/{business_id}/inventory/purchase-orders")
def read_purchase_orders(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return {"purchase_orders": list_purchase_orders(db, business_id=business_id)}


@router.post("/{business_id}/inventory/purchase-orders", status_code=status.HTTP_201_CREATED)
def create_po_endpoint(
    business_id: uuid.UUID,
    payload: POCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    return create_purchase_order(
        db,
        business_id=business_id,
        user_id=current_user.id,
        po_number=payload.po_number,
        supplier_id=payload.supplier_id,
        store_id=payload.store_id,
        expected_delivery_date=payload.expected_delivery_date,
        notes=payload.notes,
        items=[it.model_dump() for it in payload.items],
    )
