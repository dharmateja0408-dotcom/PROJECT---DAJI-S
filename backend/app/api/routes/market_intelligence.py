import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.schemas.market_intelligence import (
    CompetitorProductMappingCreate,
    CompetitorProductMappingRead,
    MarketCompetitorCreate,
    MarketCompetitorRead,
    MarketDataSourceCreate,
    MarketDataSourceRead,
    MarketObservationCreate,
    MarketObservationRead,
    MarketObservationVerification,
    VerificationStatus,
)
from app.services.market_intelligence import (
    MarketInvalidObservation,
    MarketResourceConflict,
    MarketResourceNotFound,
    create_competitor,
    create_data_source,
    create_market_observation,
    create_product_mapping,
    list_competitors,
    list_data_sources,
    list_market_observations,
    list_product_mappings,
    verify_market_observation,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Market Intelligence"])


def _raise_market_error(exc):
    if isinstance(exc, MarketResourceNotFound):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, MarketResourceConflict):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, MarketInvalidObservation):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise exc


@router.post("/{business_id}/market/competitors", response_model=MarketCompetitorRead, status_code=201)
def create_competitor_endpoint(
    business_id: uuid.UUID,
    payload: MarketCompetitorCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        return create_competitor(db, business_id=business_id, user_id=current_user.id, payload=payload)
    except (MarketResourceConflict, MarketResourceNotFound, MarketInvalidObservation) as exc:
        _raise_market_error(exc)


@router.get("/{business_id}/market/competitors", response_model=list[MarketCompetitorRead])
def read_competitors(
    business_id: uuid.UUID,
    include_inactive: bool = False,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return list_competitors(db, business_id=business_id, include_inactive=include_inactive)


@router.post("/{business_id}/market/sources", response_model=MarketDataSourceRead, status_code=201)
def create_source_endpoint(
    business_id: uuid.UUID,
    payload: MarketDataSourceCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        return create_data_source(db, business_id=business_id, user_id=current_user.id, payload=payload)
    except (MarketResourceConflict, MarketResourceNotFound, MarketInvalidObservation) as exc:
        _raise_market_error(exc)


@router.get("/{business_id}/market/sources", response_model=list[MarketDataSourceRead])
def read_sources(
    business_id: uuid.UUID,
    include_inactive: bool = False,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return list_data_sources(db, business_id=business_id, include_inactive=include_inactive)


@router.post("/{business_id}/market/mappings", response_model=CompetitorProductMappingRead, status_code=201)
def create_mapping_endpoint(
    business_id: uuid.UUID,
    payload: CompetitorProductMappingCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        return create_product_mapping(db, business_id=business_id, user_id=current_user.id, payload=payload)
    except (MarketResourceConflict, MarketResourceNotFound, MarketInvalidObservation) as exc:
        _raise_market_error(exc)


@router.get("/{business_id}/market/mappings", response_model=list[CompetitorProductMappingRead])
def read_mappings(
    business_id: uuid.UUID,
    competitor_id: uuid.UUID | None = None,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return list_product_mappings(db, business_id=business_id, competitor_id=competitor_id)


@router.post("/{business_id}/market/observations", response_model=MarketObservationRead, status_code=201)
def create_observation_endpoint(
    business_id: uuid.UUID,
    payload: MarketObservationCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        return create_market_observation(db, business_id=business_id, user_id=current_user.id, payload=payload)
    except (MarketResourceConflict, MarketResourceNotFound, MarketInvalidObservation) as exc:
        _raise_market_error(exc)


@router.get("/{business_id}/market/observations", response_model=list[MarketObservationRead])
def read_observations(
    business_id: uuid.UUID,
    competitor_id: uuid.UUID | None = None,
    mapping_id: uuid.UUID | None = None,
    verification_status: VerificationStatus | None = None,
    observed_from: datetime | None = None,
    observed_to: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    if observed_from is not None and observed_from.tzinfo is None:
        raise HTTPException(status_code=422, detail="observed_from must include a timezone offset.")
    if observed_to is not None and observed_to.tzinfo is None:
        raise HTTPException(status_code=422, detail="observed_to must include a timezone offset.")
    if observed_from is not None and observed_to is not None and observed_from > observed_to:
        raise HTTPException(status_code=422, detail="observed_from must be on or before observed_to.")
    return list_market_observations(
        db, business_id=business_id, competitor_id=competitor_id,
        mapping_id=mapping_id, verification_status=verification_status,
        observed_from=observed_from, observed_to=observed_to,
        limit=limit, offset=offset,
    )


@router.post("/{business_id}/market/observations/{observation_id}/verification", response_model=MarketObservationRead)
def verify_observation_endpoint(
    business_id: uuid.UUID,
    observation_id: uuid.UUID,
    payload: MarketObservationVerification,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        return verify_market_observation(
            db, business_id=business_id, observation_id=observation_id,
            user_id=current_user.id, payload=payload,
        )
    except (MarketResourceConflict, MarketResourceNotFound, MarketInvalidObservation) as exc:
        _raise_market_error(exc)
