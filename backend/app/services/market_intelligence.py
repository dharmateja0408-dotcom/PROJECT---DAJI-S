import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Business,
    CompetitorProductMapping,
    ImportBatch,
    MarketCompetitor,
    MarketDataSource,
    MarketObservation,
    Product,
)
from app.schemas.market_intelligence import (
    CompetitorProductMappingCreate,
    MarketCompetitorCreate,
    MarketDataSourceCreate,
    MarketObservationCreate,
    MarketObservationVerification,
)


class MarketResourceNotFound(Exception):
    pass


class MarketResourceConflict(Exception):
    pass


class MarketInvalidObservation(Exception):
    pass


def _normalized_name(name: str) -> str:
    return " ".join(name.split()).casefold()


def _url(value) -> str | None:
    return str(value) if value is not None else None


def _commit_new(db: Session, record):
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except IntegrityError as exc:
        db.rollback()
        raise MarketResourceConflict("A matching market record already exists or violates a database constraint.") from exc


def create_competitor(db: Session, *, business_id: uuid.UUID, user_id: uuid.UUID, payload: MarketCompetitorCreate):
    normalized = _normalized_name(payload.name)
    existing = db.execute(select(MarketCompetitor.id).where(
        MarketCompetitor.business_id == business_id,
        MarketCompetitor.normalized_name == normalized,
    )).scalar_one_or_none()
    if existing:
        raise MarketResourceConflict("A competitor with this name already exists for this business.")
    record = MarketCompetitor(
        business_id=business_id,
        name=payload.name,
        normalized_name=normalized,
        website_url=_url(payload.website_url),
        city=payload.city,
        region=payload.region,
        country_code=payload.country_code,
        notes=payload.notes,
        created_by_user_id=user_id,
    )
    return _commit_new(db, record)


def list_competitors(db: Session, *, business_id: uuid.UUID, include_inactive: bool = False):
    stmt = select(MarketCompetitor).where(MarketCompetitor.business_id == business_id)
    if not include_inactive:
        stmt = stmt.where(MarketCompetitor.is_active.is_(True))
    return db.execute(stmt.order_by(MarketCompetitor.name.asc(), MarketCompetitor.id.asc())).scalars().all()


def create_data_source(db: Session, *, business_id: uuid.UUID, user_id: uuid.UUID, payload: MarketDataSourceCreate):
    normalized = _normalized_name(payload.name)
    existing = db.execute(select(MarketDataSource.id).where(
        MarketDataSource.business_id == business_id,
        MarketDataSource.normalized_name == normalized,
    )).scalar_one_or_none()
    if existing:
        raise MarketResourceConflict("A market data source with this name already exists for this business.")
    record = MarketDataSource(
        business_id=business_id,
        name=payload.name,
        normalized_name=normalized,
        source_type=payload.source_type,
        source_url=_url(payload.source_url),
        terms_url=_url(payload.terms_url),
        attribution_text=payload.attribution_text,
        notes=payload.notes,
        created_by_user_id=user_id,
    )
    return _commit_new(db, record)


def list_data_sources(db: Session, *, business_id: uuid.UUID, include_inactive: bool = False):
    stmt = select(MarketDataSource).where(MarketDataSource.business_id == business_id)
    if not include_inactive:
        stmt = stmt.where(MarketDataSource.is_active.is_(True))
    return db.execute(stmt.order_by(MarketDataSource.name.asc(), MarketDataSource.id.asc())).scalars().all()


def create_product_mapping(db: Session, *, business_id: uuid.UUID, user_id: uuid.UUID, payload: CompetitorProductMappingCreate):
    competitor = db.execute(select(MarketCompetitor).where(
        MarketCompetitor.business_id == business_id,
        MarketCompetitor.id == payload.competitor_id,
        MarketCompetitor.is_active.is_(True),
    )).scalar_one_or_none()
    product = db.execute(select(Product).where(
        Product.business_id == business_id,
        Product.sku == payload.local_sku,
    )).scalar_one_or_none()
    if competitor is None or product is None:
        raise MarketResourceNotFound("Active competitor or local product was not found in this business.")
    record = CompetitorProductMapping(
        business_id=business_id,
        competitor_id=competitor.id,
        local_sku=product.sku,
        competitor_sku=payload.competitor_sku,
        competitor_product_name=payload.competitor_product_name,
        match_method=payload.match_method,
        notes=payload.notes,
        created_by_user_id=user_id,
    )
    return _commit_new(db, record)


def list_product_mappings(db: Session, *, business_id: uuid.UUID, competitor_id: uuid.UUID | None = None):
    stmt = select(CompetitorProductMapping).where(CompetitorProductMapping.business_id == business_id)
    if competitor_id is not None:
        stmt = stmt.where(CompetitorProductMapping.competitor_id == competitor_id)
    return db.execute(stmt.order_by(CompetitorProductMapping.created_at.desc(), CompetitorProductMapping.id.asc())).scalars().all()


def create_market_observation(db: Session, *, business_id: uuid.UUID, user_id: uuid.UUID, payload: MarketObservationCreate):
    if payload.observed_at.astimezone(timezone.utc) > datetime.now(timezone.utc):
        raise MarketInvalidObservation("observed_at cannot be in the future.")
    mapping = db.execute(select(CompetitorProductMapping).where(
        CompetitorProductMapping.business_id == business_id,
        CompetitorProductMapping.id == payload.mapping_id,
    )).scalar_one_or_none()
    source = db.execute(select(MarketDataSource).where(
        MarketDataSource.business_id == business_id,
        MarketDataSource.id == payload.source_id,
        MarketDataSource.is_active.is_(True),
    )).scalar_one_or_none()
    if mapping is None or source is None:
        raise MarketResourceNotFound("Product mapping or active source was not found in this business.")
    record = MarketObservation(
        business_id=business_id,
        competitor_id=mapping.competitor_id,
        source_id=source.id,
        mapping_id=mapping.id,
        observed_at=payload.observed_at,
        observed_price=payload.observed_price,
        currency_code=payload.currency_code,
        price_unit=payload.price_unit,
        is_promotion=payload.is_promotion,
        promotion_description=payload.promotion_description,
        source_reference_url=_url(payload.source_reference_url),
        notes=payload.notes,
        verification_status="unverified",
        created_by_user_id=user_id,
    )
    return _commit_new(db, record)


def list_market_observations(
    db: Session, *, business_id: uuid.UUID,
    competitor_id: uuid.UUID | None = None,
    mapping_id: uuid.UUID | None = None,
    verification_status: str | None = None,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
):
    stmt = select(MarketObservation).where(MarketObservation.business_id == business_id)
    if competitor_id is not None:
        stmt = stmt.where(MarketObservation.competitor_id == competitor_id)
    if mapping_id is not None:
        stmt = stmt.where(MarketObservation.mapping_id == mapping_id)
    if verification_status is not None:
        stmt = stmt.where(MarketObservation.verification_status == verification_status)
    if observed_from is not None:
        stmt = stmt.where(MarketObservation.observed_at >= observed_from)
    if observed_to is not None:
        stmt = stmt.where(MarketObservation.observed_at <= observed_to)
    stmt = stmt.order_by(MarketObservation.observed_at.desc(), MarketObservation.id.desc()).offset(offset).limit(limit)
    return db.execute(stmt).scalars().all()


def verify_market_observation(
    db: Session, *, business_id: uuid.UUID, observation_id: uuid.UUID,
    user_id: uuid.UUID, payload: MarketObservationVerification,
):
    record = db.execute(select(MarketObservation).where(
        MarketObservation.business_id == business_id,
        MarketObservation.id == observation_id,
    ).with_for_update()).scalar_one_or_none()
    if record is None:
        raise MarketResourceNotFound("Market observation not found.")
    if record.verification_status != "unverified":
        raise MarketResourceConflict("Market observation verification is final and cannot be changed.")
    record.verification_status = payload.status
    record.verified_by_user_id = user_id
    record.verified_at = datetime.now(timezone.utc)
    record.verification_note = payload.note
    try:
        db.commit()
        db.refresh(record)
    except IntegrityError as exc:
        db.rollback()
        raise MarketResourceConflict("Market observation verification could not be saved.") from exc
    return record
