"""Upgrade 5 — Customer Intelligence 2.0 API Routes."""

import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.core.security_utils import mask_email, mask_phone
from app.db.models import BusinessMembership, CustomerRecord, CustomerTransaction
from app.db.session import get_db
from app.services.customer_intelligence_v2 import get_customer_intelligence_v2, get_market_basket_analysis

router = APIRouter(prefix="/api/v1/businesses", tags=["Customer Intelligence 2.0"])


class CustomerTxIngestPayload(BaseModel):
    external_customer_id: str = Field(min_length=1, max_length=120)
    display_label: str | None = Field(default=None, max_length=120)
    email: str | None = None
    phone: str | None = None
    transaction_id: str = Field(min_length=1, max_length=120)
    transaction_date: datetime
    gross_amount: Decimal = Field(ge=0)
    discount_amount: Decimal = Field(default=Decimal("0"), ge=0)
    net_amount: Decimal = Field(ge=0)
    estimated_cost: Decimal | None = Field(default=None, ge=0)
    item_count: int = Field(default=1, ge=0)
    channel: str = Field(default="in_store", max_length=30)
    store_id: uuid.UUID | None = None


@router.get("/{business_id}/customers/intelligence-v2")
def read_customer_v2(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    # Hide masked contact strings from analyst role if desired; owners/managers see masked values.
    include_masked = membership.role in ("owner", "manager")
    return get_customer_intelligence_v2(db, business_id=business_id, include_pii_masked=include_masked)


@router.get("/{business_id}/customers/market-basket")
def read_market_basket(
    business_id: uuid.UUID,
    min_support: float = Query(default=0.02, ge=0.001, le=1.0),
    limit: int = Query(default=20, ge=1, le=100),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return get_market_basket_analysis(db, business_id=business_id, min_support=min_support, limit=limit)


@router.post("/{business_id}/customers/transactions", status_code=status.HTTP_201_CREATED)
def ingest_customer_transaction(
    business_id: uuid.UUID,
    payload: CustomerTxIngestPayload,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    rec = db.execute(
        select(CustomerRecord).where(
            CustomerRecord.business_id == business_id,
            CustomerRecord.external_customer_id == payload.external_customer_id,
        )
    ).scalar_one_or_none()
    if rec is None:
        rec = CustomerRecord(
            business_id=business_id,
            store_id=payload.store_id,
            external_customer_id=payload.external_customer_id,
            display_label=payload.display_label,
            email_masked=mask_email(payload.email),
            phone_masked=mask_phone(payload.phone),
            first_seen_at=payload.transaction_date,
            last_seen_at=payload.transaction_date,
        )
        db.add(rec)
        db.flush()
    else:
        if rec.first_seen_at is None or payload.transaction_date < rec.first_seen_at:
            rec.first_seen_at = payload.transaction_date
        if rec.last_seen_at is None or payload.transaction_date > rec.last_seen_at:
            rec.last_seen_at = payload.transaction_date

    tx = CustomerTransaction(
        business_id=business_id,
        store_id=payload.store_id,
        customer_id=rec.id,
        transaction_id=payload.transaction_id,
        transaction_date=payload.transaction_date,
        gross_amount=payload.gross_amount,
        discount_amount=payload.discount_amount,
        net_amount=payload.net_amount,
        estimated_cost=payload.estimated_cost,
        item_count=payload.item_count,
        channel=payload.channel,
    )
    db.add(tx)
    db.commit()
    return {"customer_id": str(rec.id), "transaction_id": tx.transaction_id}
