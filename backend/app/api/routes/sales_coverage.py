import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.sales_coverage import (
    SalesCoverageCreate,
    SalesCoverageRead,
    SalesCoverageRevoke,
    SalesCoverageSummaryRead,
)
from app.services.sales_coverage import (
    SalesCoverageAlreadyRevokedError,
    create_sales_coverage_declaration,
    get_sales_coverage_summary,
    list_sales_coverage_declarations,
    revoke_sales_coverage_declaration,
)


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Sales Data Coverage"],
)


def _get_business(db: Session, business_id: uuid.UUID) -> Business:
    business = db.get(Business, business_id)

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    return business


def _get_business_zone(business: Business) -> ZoneInfo:
    try:
        return ZoneInfo(business.timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The business timezone configuration is invalid.",
        ) from None


@router.post(
    "/{business_id}/sales/coverage",
    response_model=SalesCoverageRead,
    status_code=status.HTTP_201_CREATED,
)
def create_coverage(
    business_id: uuid.UUID,
    payload: SalesCoverageCreate,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager")
    ),
    db: Session = Depends(get_db),
):
    business = _get_business(db, business_id)
    business_zone = _get_business_zone(business)

    business_today = datetime.now(business_zone).date()

    if payload.end_date > business_today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Sales coverage cannot extend into a future business date.",
        )

    return create_sales_coverage_declaration(
        db,
        business_id=business_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        business_timezone=business.timezone,
        declared_by_user_id=current_user.id,
        declaration_note=payload.declaration_note,
    )


@router.get(
    "/{business_id}/sales/coverage",
    response_model=list[SalesCoverageRead],
)
def read_coverage(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner", "manager", "analyst", "viewer"
        )
    ),
    db: Session = Depends(get_db),
):
    _get_business(db, business_id)

    return list_sales_coverage_declarations(
        db,
        business_id=business_id,
    )


@router.post(
    "/{business_id}/sales/coverage/{declaration_id}/revoke",
    response_model=SalesCoverageRead,
)
def revoke_coverage(
    business_id: uuid.UUID,
    declaration_id: uuid.UUID,
    payload: SalesCoverageRevoke,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager")
    ),
    db: Session = Depends(get_db),
):
    _get_business(db, business_id)

    try:
        declaration = revoke_sales_coverage_declaration(
            db,
            business_id=business_id,
            declaration_id=declaration_id,
            revoked_by_user_id=current_user.id,
            reason=payload.reason,
        )
    except SalesCoverageAlreadyRevokedError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This sales coverage declaration has already been revoked.",
        ) from None

    if declaration is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sales coverage declaration not found.",
        )

    return declaration


@router.get(
    "/{business_id}/sales/coverage/summary",
    response_model=SalesCoverageSummaryRead,
)
def read_coverage_summary(
    business_id: uuid.UUID,
    start_date: date = Query(...),
    end_date: date = Query(...),
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner", "manager", "analyst", "viewer"
        )
    ),
    db: Session = Depends(get_db),
):
    if start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="start_date must be on or before end_date.",
        )

    business = _get_business(db, business_id)

    return get_sales_coverage_summary(
        db,
        business_id=business_id,
        business_timezone=business.timezone,
        start_date=start_date,
        end_date=end_date,
    )
