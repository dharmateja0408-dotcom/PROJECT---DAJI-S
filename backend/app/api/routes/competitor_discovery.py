"""Section 4 — Global Competitor Discovery & Product Matching API Routes."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.services.competitor_discovery import (
    discover_competitors_osm,
    list_candidates,
    list_competitor_comparisons,
    record_competitor_product_match,
    review_candidate,
    save_discovered_candidates,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Competitor Discovery"])


class DiscoverRequest(BaseModel):
    city: str = Field(min_length=2, max_length=120)
    business_type: str = Field(default="supermarket", max_length=60)
    radius_meters: int = Field(default=5000, ge=500, le=15000)
    limit: int = Field(default=20, ge=1, le=30)
    auto_save: bool = True


class ManualCandidatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    business_type: str = Field(default="supermarket", max_length=60)
    discovery_channel: str = Field(default="manual")
    address: str | None = None
    city: str | None = None
    region: str | None = None
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    latitude: float | None = None
    longitude: float | None = None
    website_url: str | None = None
    product_categories: list[str] = Field(default_factory=list)
    source_name: str = Field(default="manual", max_length=120)
    source_url: str | None = None


class ReviewCandidatePayload(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|paused)$")
    note: str | None = Field(default=None, max_length=500)


class ProductMatchPayload(BaseModel):
    competitor_id: uuid.UUID
    local_sku: str = Field(min_length=1, max_length=100)
    competitor_product_name: str = Field(min_length=1, max_length=255)
    competitor_sku: str | None = None
    gtin_ean_upc: str | None = None
    brand: str | None = None
    package_size: str | None = None
    observed_price: Decimal | None = Field(default=None, gt=0)
    currency_code: str = Field(default="INR", min_length=3, max_length=3)
    in_stock: bool | None = None
    is_promotion: bool = False
    promotion_text: str | None = None
    source_name: str = Field(default="manual", max_length=120)
    source_url: str | None = None


def _serialize_candidate(c) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "business_type": c.business_type,
        "discovery_channel": c.discovery_channel,
        "address": c.address,
        "city": c.city,
        "region": c.region,
        "country_code": c.country_code,
        "latitude": float(c.latitude) if c.latitude is not None else None,
        "longitude": float(c.longitude) if c.longitude is not None else None,
        "website_url": c.website_url,
        "product_categories": c.product_categories or [],
        "source_name": c.source_name,
        "source_url": c.source_url,
        "verification_status": c.verification_status,
        "confidence_score": float(c.confidence_score),
        "confidence_label": c.confidence_label,
        "promoted_competitor_id": str(c.promoted_competitor_id) if c.promoted_competitor_id else None,
        "observed_at": c.observed_at.isoformat(),
        "reviewed_at": c.reviewed_at.isoformat() if c.reviewed_at else None,
        "review_note": c.review_note,
        "verification_reasons": (c.raw_metadata_json or {}).get("verification_reasons", []),
    }


@router.post("/{business_id}/market/discovery/search")
def search_competitors_endpoint(
    business_id: uuid.UUID,
    payload: DiscoverRequest,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    discovery = discover_competitors_osm(
        city=payload.city,
        business_type=payload.business_type,
        radius_meters=payload.radius_meters,
        limit=payload.limit,
    )
    saved = None
    if payload.auto_save and discovery["candidates"]:
        saved = save_discovered_candidates(db, business_id=business_id, candidates=discovery["candidates"])
    return {**discovery, "saved": saved}


@router.post("/{business_id}/market/discovery/candidates", status_code=status.HTTP_201_CREATED)
def add_candidate_endpoint(
    business_id: uuid.UUID,
    payload: ManualCandidatePayload,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    res = save_discovered_candidates(db, business_id=business_id, candidates=[payload.model_dump()])
    return res


@router.get("/{business_id}/market/discovery/candidates")
def read_candidates_endpoint(
    business_id: uuid.UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    rows = list_candidates(db, business_id=business_id, status=status_filter)
    return {"candidates": [_serialize_candidate(c) for c in rows]}


@router.post("/{business_id}/market/discovery/candidates/{candidate_id}/review")
def review_candidate_endpoint(
    business_id: uuid.UUID,
    candidate_id: uuid.UUID,
    payload: ReviewCandidatePayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        cand = review_candidate(
            db,
            business_id=business_id,
            candidate_id=candidate_id,
            user_id=current_user.id,
            decision=payload.decision,
            note=payload.note,
        )
        return _serialize_candidate(cand)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{business_id}/market/discovery/matches", status_code=status.HTTP_201_CREATED)
def create_product_match_endpoint(
    business_id: uuid.UUID,
    payload: ProductMatchPayload,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        m = record_competitor_product_match(db, business_id=business_id, **payload.model_dump())
        return {
            "id": str(m.id),
            "local_sku": m.local_sku,
            "match_classification": m.match_classification,
            "match_score": float(m.match_score),
            "match_reasons": m.match_reasons_json or [],
        }
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{business_id}/market/discovery/comparisons")
def read_comparisons_endpoint(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return {"comparisons": list_competitor_comparisons(db, business_id=business_id)}
