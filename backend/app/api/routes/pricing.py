"""Upgrade 11 — Smart Pricing Intelligence API Routes."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.services.pricing_intelligence import (
    decide_pricing_scenario,
    get_pricing_intelligence,
    list_pricing_scenarios,
    simulate_pricing_scenario,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Pricing Intelligence"])


class ScenarioPayload(BaseModel):
    sku: str = Field(min_length=1, max_length=100)
    proposed_price: Decimal = Field(gt=0)
    name: str | None = Field(default=None, max_length=150)
    assumed_elasticity: float = Field(default=-1.2, ge=-5.0, le=2.0)
    horizon_days: int = Field(default=30, ge=1, le=365)
    save: bool = True


class ScenarioDecisionPayload(BaseModel):
    decision: str = Field(pattern="^(approved|rejected|archived)$")
    note: str | None = Field(default=None, max_length=500)


@router.get("/{business_id}/pricing/intelligence")
def read_pricing_intelligence(
    business_id: uuid.UUID,
    target_margin_pct: float = Query(default=20.0, ge=1.0, le=90.0),
    lookback_days: int = Query(default=30, ge=7, le=365),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    return get_pricing_intelligence(
        db,
        business_id=business_id,
        target_margin_pct=target_margin_pct,
        lookback_days=lookback_days,
    )


@router.post("/{business_id}/pricing/scenarios", status_code=status.HTTP_201_CREATED)
def simulate_scenario_endpoint(
    business_id: uuid.UUID,
    payload: ScenarioPayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    try:
        return simulate_pricing_scenario(
            db,
            business_id=business_id,
            user_id=current_user.id,
            **payload.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{business_id}/pricing/scenarios")
def read_scenarios(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst")),
    db: Session = Depends(get_db),
):
    rows = list_pricing_scenarios(db, business_id=business_id)
    return {
        "scenarios": [
            {
                "id": str(s.id),
                "sku": s.sku,
                "name": s.name,
                "current_price": str(s.current_price),
                "proposed_price": str(s.proposed_price),
                "assumed_elasticity": float(s.assumed_elasticity) if s.assumed_elasticity is not None else None,
                "elasticity_source": s.elasticity_source,
                "estimated_demand_delta_pct": float(s.estimated_demand_delta_pct) if s.estimated_demand_delta_pct is not None else None,
                "estimated_revenue_delta": str(s.estimated_revenue_delta) if s.estimated_revenue_delta is not None else None,
                "estimated_profit_delta": str(s.estimated_profit_delta) if s.estimated_profit_delta is not None else None,
                "status": s.status,
                "requires_owner_approval": s.requires_owner_approval,
                "assumptions": s.assumptions_json,
                "notes": s.notes,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ]
    }


@router.post("/{business_id}/pricing/scenarios/{scenario_id}/decision")
def decide_scenario_endpoint(
    business_id: uuid.UUID,
    scenario_id: uuid.UUID,
    payload: ScenarioDecisionPayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner")),
    db: Session = Depends(get_db),
):
    try:
        s = decide_pricing_scenario(
            db,
            business_id=business_id,
            scenario_id=scenario_id,
            user_id=current_user.id,
            decision=payload.decision,
            note=payload.note,
        )
        return {"id": str(s.id), "status": s.status, "approved_at": s.approved_at.isoformat() if s.approved_at else None}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
