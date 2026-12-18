import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import Business, BusinessMembership
from app.db.session import get_db
from app.schemas.inventory import InventorySummaryRead
from app.services.inventory_analytics import get_inventory_summary


router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Inventory Intelligence"],
)


@router.get(
    "/{business_id}/inventory/summary",
    response_model=InventorySummaryRead,
)
def read_inventory_summary(
    business_id: uuid.UUID,
    product_limit: int = Query(default=50, ge=1, le=200),
    membership: BusinessMembership = Depends(
        require_business_roles(
            "owner",
            "manager",
            "analyst",
            "viewer",
        )
    ),
    db: Session = Depends(get_db),
):
    business = db.get(Business, business_id)

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    return get_inventory_summary(
        db,
        business_id=business_id,
        product_limit=product_limit,
    )
