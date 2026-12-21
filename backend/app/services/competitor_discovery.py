"""Section 4 — Global Competitor Discovery & Market Intelligence Redesign.

Implements the mandatory workflow:
  DISCOVER -> VERIFY -> APPROVE -> TRACK -> ANALYSE

Uses optional authorized public APIs (OpenStreetMap Nominatim + Overpass) for
nearby physical retail discovery and manual/feed ingestion for online retailers
and marketplaces. Never fabricates competitor prices or claims unverified
matches are identical.
"""

import hashlib
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    CompetitorCandidate,
    CompetitorProductMatch,
    MarketCompetitor,
    Product,
)
from app.services.audit import record_audit_event


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", name.lower())).strip()


def _fingerprint(name: str, city: str | None, website: str | None, channel: str) -> str:
    basis = f"{_normalize_name(name)}|{(city or '').lower().strip()}|{(website or '').lower().strip()}|{channel}"
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:48]


def _confidence_label(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.55:
        return "medium"
    return "low"


def _compute_verification_score(cand: dict[str, Any]) -> tuple[float, list[str]]:
    score = 0.25
    reasons: list[str] = []
    if cand.get("name"):
        score += 0.15
        reasons.append("business_name_present")
    if cand.get("address") or (cand.get("latitude") is not None and cand.get("longitude") is not None):
        score += 0.25
        reasons.append("location_verified")
    if cand.get("website_url"):
        score += 0.15
        reasons.append("online_presence_present")
    if cand.get("product_categories"):
        score += 0.1
        reasons.append("categories_identified")
    if cand.get("source_url"):
        score += 0.1
        reasons.append("source_attributed")
    return min(0.99, round(score, 2)), reasons


def discover_competitors_osm(
    *,
    city: str,
    business_type: str = "supermarket",
    radius_meters: int = 5000,
    limit: int = 20,
) -> dict[str, Any]:
    """Discover nearby physical retail stores via OpenStreetMap Nominatim + Overpass (free public API)."""
    if not settings.ENABLE_OSM_DISCOVERY:
        return {
            "provider": "openstreetmap",
            "status": "disabled",
            "candidates": [],
            "message": "OpenStreetMap discovery is disabled by server configuration.",
        }

    headers = {"User-Agent": "DAJIS-Retail-Intelligence/2.0 (local research)"}
    try:
        with httpx.Client(timeout=10.0, headers=headers) as client:
            geo_resp = client.get(
                settings.OSM_NOMINATIM_URL,
                params={"q": city, "format": "json", "limit": 1},
            )
            geo_resp.raise_for_status()
            geo_results = geo_resp.json()
            if not geo_results:
                return {
                    "provider": "openstreetmap",
                    "status": "no_location_match",
                    "candidates": [],
                    "message": f"Could not geocode location '{city}'. Try a city name with country (e.g. 'Hyderabad, India').",
                }
            lat = float(geo_results[0]["lat"])
            lon = float(geo_results[0]["lon"])

            shop_filter = "supermarket|convenience|greengrocer|department_store|wholesale"
            if "pharmacy" in business_type.lower():
                shop_filter = "chemist|pharmacy"
            elif "bakery" in business_type.lower():
                shop_filter = "bakery|pastry|supermarket"

            query = (
                f'[out:json][timeout:10];'
                f'node["shop"~"{shop_filter}"](around:{min(radius_meters, 15000)},{lat},{lon});'
                f'out body {min(limit, 30)};'
            )
            ov_resp = client.post(settings.OSM_OVERPASS_URL, data={"data": query})
            ov_resp.raise_for_status()
            elements = ov_resp.json().get("elements", [])

        candidates = []
        for el in elements:
            tags = el.get("tags", {})
            name = tags.get("name") or tags.get("brand")
            if not name:
                continue
            addr_parts = [tags.get("addr:street"), tags.get("addr:suburb"), tags.get("addr:city")]
            addr = ", ".join(p for p in addr_parts if p) or None
            candidates.append({
                "name": name[:180],
                "business_type": tags.get("shop", business_type),
                "discovery_channel": "nearby_physical",
                "address": addr,
                "city": tags.get("addr:city") or city.split(",")[0].strip(),
                "region": tags.get("addr:state"),
                "country_code": (tags.get("addr:country") or "IN").upper()[:2],
                "latitude": el.get("lat"),
                "longitude": el.get("lon"),
                "website_url": tags.get("website") or tags.get("contact:website"),
                "product_categories": [tags.get("shop", "retail")],
                "source_name": "OpenStreetMap Overpass",
                "source_url": f"https://www.openstreetmap.org/node/{el.get('id')}",
                "raw_metadata_json": {"osm_id": el.get("id"), "brand": tags.get("brand")},
            })

        return {
            "provider": "openstreetmap",
            "status": "ok",
            "center": {"latitude": lat, "longitude": lon, "display_name": geo_results[0].get("display_name")},
            "candidates": candidates,
            "message": f"Discovered {len(candidates)} nearby physical competitor candidate(s) from OpenStreetMap.",
        }
    except Exception as exc:
        return {
            "provider": "openstreetmap",
            "status": "unavailable",
            "candidates": [],
            "message": (
                f"Live OpenStreetMap discovery unavailable in this environment ({str(exc)[:140]}). "
                "Add competitors manually or retry when outbound public API access is enabled."
            ),
        }


def save_discovered_candidates(
    db: Session,
    *,
    business_id: uuid.UUID,
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Deduplicate, score, and persist candidate competitors in 'discovered' / 'verified' state."""
    created = 0
    duplicates = 0
    saved_ids: list[str] = []

    for c in candidates:
        name = str(c.get("name") or "").strip()
        if not name:
            continue
        channel = c.get("discovery_channel") or "manual"
        fp = _fingerprint(name, c.get("city"), c.get("website_url"), channel)
        exists = db.execute(
            select(CompetitorCandidate).where(
                CompetitorCandidate.business_id == business_id,
                CompetitorCandidate.dedupe_fingerprint == fp,
            )
        ).scalar_one_or_none()
        if exists is not None:
            duplicates += 1
            continue

        score, reasons = _compute_verification_score(c)
        status = "verified" if score >= 0.7 else "discovered"
        meta = dict(c.get("raw_metadata_json") or {})
        meta["verification_reasons"] = reasons

        row = CompetitorCandidate(
            business_id=business_id,
            name=name[:180],
            normalized_name=_normalize_name(name)[:180],
            dedupe_fingerprint=fp,
            business_type=str(c.get("business_type") or "supermarket")[:60],
            discovery_channel=channel if channel in (
                "nearby_physical", "online_retailer", "marketplace", "local_chain", "manual", "public_api"
            ) else "manual",
            address=c.get("address"),
            city=c.get("city"),
            region=c.get("region"),
            country_code=str(c.get("country_code") or "IN").upper()[:2],
            latitude=Decimal(str(c["latitude"])) if c.get("latitude") is not None else None,
            longitude=Decimal(str(c["longitude"])) if c.get("longitude") is not None else None,
            website_url=c.get("website_url"),
            product_categories=c.get("product_categories") or [],
            source_name=str(c.get("source_name") or "manual")[:120],
            source_url=c.get("source_url"),
            verification_status=status,
            confidence_score=Decimal(str(score)),
            confidence_label=_confidence_label(score),
            raw_metadata_json=meta,
        )
        db.add(row)
        db.flush()
        saved_ids.append(str(row.id))
        created += 1

    db.commit()
    return {"created": created, "duplicates_skipped": duplicates, "candidate_ids": saved_ids}


def list_candidates(
    db: Session,
    *,
    business_id: uuid.UUID,
    status: str | None = None,
) -> list[CompetitorCandidate]:
    stmt = select(CompetitorCandidate).where(CompetitorCandidate.business_id == business_id)
    if status:
        stmt = stmt.where(CompetitorCandidate.verification_status == status)
    stmt = stmt.order_by(desc(CompetitorCandidate.confidence_score), desc(CompetitorCandidate.created_at))
    return list(db.execute(stmt).scalars().all())


def review_candidate(
    db: Session,
    *,
    business_id: uuid.UUID,
    candidate_id: uuid.UUID,
    user_id: uuid.UUID,
    decision: str,
    note: str | None = None,
) -> CompetitorCandidate:
    """Owner approves, rejects, or pauses a discovered competitor candidate.

    Approving promotes the candidate into market_competitors so it becomes an
    actively tracked competitor.
    """
    if decision not in ("approved", "rejected", "paused"):
        raise ValueError("Decision must be 'approved', 'rejected', or 'paused'.")
    cand = db.execute(
        select(CompetitorCandidate).where(
            CompetitorCandidate.id == candidate_id,
            CompetitorCandidate.business_id == business_id,
        )
    ).scalar_one_or_none()
    if cand is None:
        raise LookupError("Competitor candidate not found.")

    cand.verification_status = decision
    cand.reviewed_by_user_id = user_id
    cand.reviewed_at = datetime.now(timezone.utc)
    cand.review_note = note

    if decision == "approved" and cand.promoted_competitor_id is None:
        norm = _normalize_name(cand.name)[:150]
        existing_comp = db.execute(
            select(MarketCompetitor).where(
                MarketCompetitor.business_id == business_id,
                MarketCompetitor.normalized_name == norm,
            )
        ).scalar_one_or_none()
        if existing_comp is None:
            existing_comp = MarketCompetitor(
                business_id=business_id,
                name=cand.name[:150],
                normalized_name=norm,
                website_url=cand.website_url,
                city=cand.city,
                region=cand.region,
                country_code=cand.country_code,
                notes=f"Approved from discovery ({cand.source_name}, confidence {cand.confidence_label}).",
                is_active=True,
                created_by_user_id=user_id,
            )
            db.add(existing_comp)
            db.flush()
        else:
            existing_comp.is_active = True
        cand.promoted_competitor_id = existing_comp.id
    elif decision in ("paused", "rejected") and cand.promoted_competitor_id is not None:
        comp = db.get(MarketCompetitor, cand.promoted_competitor_id)
        if comp is not None:
            comp.is_active = False

    record_audit_event(
        db,
        business_id=business_id,
        user_id=user_id,
        action=f"competitor.candidate_{decision}",
        resource_type="competitor_candidate",
        resource_id=str(cand.id),
        summary=f"Competitor candidate '{cand.name}' marked as {decision}.",
    )
    db.commit()
    db.refresh(cand)
    return cand


def _tokenize(text: str) -> set[str]:
    return {t for t in _normalize_name(text).split() if len(t) >= 2}


def match_competitor_product(
    local_product: Product,
    *,
    competitor_product_name: str,
    competitor_sku: str | None = None,
    gtin_ean_upc: str | None = None,
    brand: str | None = None,
    package_size: str | None = None,
) -> tuple[str, float, list[str]]:
    """Classify product match transparently using barcode/SKU/name/brand/pack tokens."""
    reasons: list[str] = []
    score = 0.0

    # Exact SKU or GTIN/EAN/UPC barcode check
    if competitor_sku and competitor_sku.strip().lower() == local_product.sku.strip().lower():
        return "exact", 100.0, ["exact_sku_match"]
    if gtin_ean_upc and gtin_ean_upc.strip().lower() == local_product.sku.strip().lower():
        return "exact", 100.0, ["exact_gtin_barcode_match"]

    local_tokens = _tokenize(local_product.product_name)
    comp_tokens = _tokenize(competitor_product_name)
    if local_tokens and comp_tokens:
        overlap = local_tokens & comp_tokens
        jaccard = len(overlap) / len(local_tokens | comp_tokens)
        score += jaccard * 65.0
        if jaccard >= 0.85:
            reasons.append("very_high_name_overlap")
        elif jaccard >= 0.5:
            reasons.append("moderate_name_overlap")
        elif overlap:
            reasons.append("partial_name_overlap")

    # Package size check (e.g. 1kg, 500g, 1l)
    size_pat = r"\b\d+(?:\.\d+)?\s*(?:kg|g|gm|ml|l|ltr|pack|pcs|pc)\b"
    local_sizes = set(re.findall(size_pat, local_product.product_name.lower()))
    comp_sizes = set(re.findall(size_pat, f"{competitor_product_name} {package_size or ''}".lower()))
    if local_sizes and comp_sizes:
        if local_sizes & comp_sizes:
            score += 20.0
            reasons.append("package_size_match")
        else:
            score -= 25.0
            reasons.append("package_size_mismatch_penalty")

    if brand and brand.lower() in local_product.product_name.lower():
        score += 15.0
        reasons.append("brand_match")

    score = max(0.0, min(100.0, round(score, 2)))
    if score >= 95:
        return "exact", score, reasons
    if score >= 68:
        return "high_confidence_probable", score, reasons
    if score >= 38:
        return "low_confidence_probable", score, reasons
    return "unmatched", score, reasons or ["insufficient_attribute_overlap"]


def record_competitor_product_match(
    db: Session,
    *,
    business_id: uuid.UUID,
    competitor_id: uuid.UUID,
    local_sku: str,
    competitor_product_name: str,
    competitor_sku: str | None = None,
    gtin_ean_upc: str | None = None,
    brand: str | None = None,
    package_size: str | None = None,
    observed_price: Decimal | None = None,
    currency_code: str = "INR",
    in_stock: bool | None = None,
    is_promotion: bool = False,
    promotion_text: str | None = None,
    source_name: str = "manual",
    source_url: str | None = None,
) -> CompetitorProductMatch:
    product = db.execute(
        select(Product).where(Product.business_id == business_id, Product.sku == local_sku)
    ).scalar_one_or_none()
    if product is None:
        raise ValueError(f"Local product SKU '{local_sku}' not found.")
    comp = db.execute(
        select(MarketCompetitor).where(MarketCompetitor.id == competitor_id, MarketCompetitor.business_id == business_id)
    ).scalar_one_or_none()
    if comp is None:
        raise LookupError("Approved competitor not found.")

    cls, score, reasons = match_competitor_product(
        product,
        competitor_product_name=competitor_product_name,
        competitor_sku=competitor_sku,
        gtin_ean_upc=gtin_ean_upc,
        brand=brand,
        package_size=package_size,
    )
    row = CompetitorProductMatch(
        business_id=business_id,
        competitor_id=competitor_id,
        local_sku=local_sku,
        competitor_sku=competitor_sku,
        competitor_product_name=competitor_product_name,
        gtin_ean_upc=gtin_ean_upc,
        brand=brand,
        package_size=package_size,
        match_classification=cls,
        match_score=Decimal(str(score)),
        match_reasons_json=reasons,
        observed_price=observed_price,
        currency_code=currency_code.upper()[:3],
        in_stock=in_stock,
        is_promotion=is_promotion,
        promotion_text=promotion_text,
        source_name=source_name,
        source_url=source_url,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_competitor_comparisons(db: Session, *, business_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = db.execute(
        select(CompetitorProductMatch, MarketCompetitor.name, Product.product_name, Product.selling_price)
        .join(MarketCompetitor, CompetitorProductMatch.competitor_id == MarketCompetitor.id)
        .join(
            Product,
            (Product.business_id == CompetitorProductMatch.business_id)
            & (Product.sku == CompetitorProductMatch.local_sku),
        )
        .where(CompetitorProductMatch.business_id == business_id)
        .order_by(desc(CompetitorProductMatch.observed_at))
    ).all()
    out = []
    for m, comp_name, prod_name, local_price in rows:
        obs_price = float(m.observed_price) if m.observed_price is not None else None
        l_price = float(local_price)
        diff = round(l_price - obs_price, 2) if obs_price is not None else None
        diff_pct = round((l_price - obs_price) * 100.0 / obs_price, 2) if (obs_price and obs_price > 0) else None
        out.append({
            "id": str(m.id),
            "competitor_id": str(m.competitor_id),
            "competitor_name": comp_name,
            "local_sku": m.local_sku,
            "local_product_name": prod_name,
            "local_price": str(local_price),
            "competitor_product_name": m.competitor_product_name,
            "competitor_sku": m.competitor_sku,
            "gtin_ean_upc": m.gtin_ean_upc,
            "brand": m.brand,
            "package_size": m.package_size,
            "match_classification": m.match_classification,
            "match_score": float(m.match_score),
            "match_reasons": m.match_reasons_json or [],
            "observed_price": str(m.observed_price) if m.observed_price is not None else None,
            "currency_code": m.currency_code,
            "price_difference": diff,
            "price_difference_pct": diff_pct,
            "in_stock": m.in_stock,
            "is_promotion": m.is_promotion,
            "promotion_text": m.promotion_text,
            "source_name": m.source_name,
            "source_url": m.source_url,
            "observed_at": m.observed_at.isoformat(),
        })
    return out
