"""Upgrade 7 — Organization, Multi-Store, Audit Logs, and Backup/Restore API Routes."""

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
from app.services.audit import list_audit_events, record_audit_event
from app.services.backup_service import (
    create_business_backup,
    list_business_backups,
    restore_business_backup_dry_run_or_apply,
    verify_business_backup,
)
from app.services.organization_service import (
    create_store,
    get_branch_comparison,
    list_stores,
    append_store_inventory_observation,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Organization, Stores & Security"])


class StoreCreatePayload(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=150)
    store_type: str = Field(default="physical", pattern="^(physical|warehouse|online|hybrid)$")
    address: str | None = None
    city: str | None = None
    region: str | None = None
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    timezone_str: str = Field(default="Asia/Kolkata", max_length=80)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    is_primary: bool = False


class StoreInventoryPayload(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    snapshot_date: date
    quantity_on_hand: Decimal = Field(ge=0)
    reserved_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    incoming_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    wastage_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    reorder_level: Decimal | None = Field(default=None, ge=0)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    batch_number: str | None = None
    lot_number: str | None = None
    expiry_date: date | None = None


class RestorePayload(BaseModel):
    dry_run: bool = True


@router.get("/{business_id}/stores")
def read_stores(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    stores = list_stores(db, business_id=business_id)
    return {
        "stores": [
            {
                "id": str(s.id),
                "code": s.code,
                "name": s.name,
                "store_type": s.store_type,
                "address": s.address,
                "city": s.city,
                "region": s.region,
                "country_code": s.country_code,
                "timezone": s.timezone,
                "currency_code": s.currency_code,
                "latitude": float(s.latitude) if s.latitude is not None else None,
                "longitude": float(s.longitude) if s.longitude is not None else None,
                "is_primary": s.is_primary,
                "is_active": s.is_active,
                "created_at": s.created_at.isoformat(),
            }
            for s in stores
        ]
    }


@router.post("/{business_id}/stores", status_code=status.HTTP_201_CREATED)
def create_store_endpoint(
    business_id: uuid.UUID,
    payload: StoreCreatePayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    s = create_store(db, business_id=business_id, user_id=current_user.id, **payload.model_dump())
    return {"id": str(s.id), "code": s.code, "name": s.name, "is_primary": s.is_primary}


@router.post("/{business_id}/stores/{store_id}/inventory", status_code=status.HTTP_201_CREATED)
def append_store_inventory_observation_endpoint(
    business_id: uuid.UUID,
    store_id: uuid.UUID,
    payload: StoreInventoryPayload,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        snap = append_store_inventory_observation(db, business_id=business_id, store_id=store_id, **payload.model_dump())
        return {"id": str(snap.id), "sku": snap.sku, "quantity_on_hand": str(snap.quantity_on_hand)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{business_id}/stores/comparison")
def read_branch_comparison(
    business_id: uuid.UUID,
    lookback_days: int = Query(default=30, ge=7, le=365),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return get_branch_comparison(db, business_id=business_id, lookback_days=lookback_days)


@router.get("/{business_id}/audit-logs")
def read_audit_logs(
    business_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=500),
    action_prefix: str | None = Query(default=None),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    rows = list_audit_events(db, business_id=business_id, limit=limit, action_prefix=action_prefix)
    return {
        "logs": [
            {
                "id": str(e.id),
                "user_id": str(e.user_id) if e.user_id else None,
                "action": e.action,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "summary": e.summary,
                "details": e.details_json,
                "created_at": e.created_at.isoformat(),
            }
            for e in rows
        ]
    }


@router.get("/{business_id}/backups")
def read_backups(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner")),
):
    return {"backups": list_business_backups(business_id)}


@router.post("/{business_id}/backups", status_code=status.HTTP_201_CREATED)
def create_backup_endpoint(
    business_id: uuid.UUID,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner")),
    db: Session = Depends(get_db),
):
    meta = create_business_backup(db, business_id=business_id, created_by_user_id=current_user.id)
    record_audit_event(
        db,
        business_id=business_id,
        user_id=current_user.id,
        action="backup.created",
        resource_type="backup",
        resource_id=meta["backup_id"],
        summary=f"Created logical backup ({meta['total_records']} records, sha256={meta['sha256'][:12]}...).",
        commit=True,
    )
    return meta


@router.post("/{business_id}/backups/{backup_id}/verify")
def verify_backup_endpoint(
    business_id: uuid.UUID,
    backup_id: str,
    membership: BusinessMembership = Depends(require_business_roles("owner")),
):
    try:
        return verify_business_backup(business_id, backup_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{business_id}/backups/{backup_id}/restore")
def restore_backup_endpoint(
    business_id: uuid.UUID,
    backup_id: str,
    payload: RestorePayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner")),
    db: Session = Depends(get_db),
):
    try:
        res = restore_business_backup_dry_run_or_apply(
            db, business_id=business_id, backup_id=backup_id, dry_run=payload.dry_run
        )
        if not payload.dry_run:
            record_audit_event(
                db,
                business_id=business_id,
                user_id=current_user.id,
                action="backup.restored",
                resource_type="backup",
                resource_id=backup_id,
                summary=f"Restored {res['total_restored']} record(s) from verified backup.",
                commit=True,
            )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
