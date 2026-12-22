"""Upgrade 1 — Automatic POS & Business Data Integrations API Routes."""

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.api.permissions import require_business_roles
from app.db.models import BusinessMembership
from app.db.session import get_db
from app.services.integrations import (
    IntegrationError,
    IntegrationNotFoundError,
    create_connection,
    get_integration_health_summary,
    ingest_webhook_payload,
    list_connections,
    list_connectors,
    list_sync_jobs,
    test_connectivity,
    trigger_sync,
    update_connection,
)

router = APIRouter(prefix="/api/v1/businesses", tags=["Data Integrations"])


class ConnectionCreatePayload(BaseModel):
    connector_key: str = Field(min_length=2, max_length=60)
    display_name: str = Field(min_length=2, max_length=150)
    store_id: uuid.UUID | None = None
    credentials: dict[str, Any] | None = None
    config_json: dict[str, Any] | None = None
    field_mapping_json: dict[str, str] | None = None
    sync_schedule_minutes: int | None = Field(default=None, ge=5, le=10080)


class ConnectionUpdatePayload(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=150)
    credentials: dict[str, Any] | None = None
    config_json: dict[str, Any] | None = None
    field_mapping_json: dict[str, str] | None = None
    sync_schedule_minutes: int | None = Field(default=None, ge=5, le=10080)
    status: str | None = None


@router.get("/{business_id}/integrations/connectors")
def read_connectors(
    business_id: uuid.UUID,
    category: str | None = Query(default=None),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
):
    return {"connectors": list_connectors(category=category)}


@router.get("/{business_id}/integrations/connections")
def read_connections(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return {"connections": list_connections(db, business_id=business_id)}


@router.post("/{business_id}/integrations/connections", status_code=status.HTTP_201_CREATED)
def create_connection_endpoint(
    business_id: uuid.UUID,
    payload: ConnectionCreatePayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        return create_connection(
            db,
            business_id=business_id,
            user_id=current_user.id,
            **payload.model_dump(),
        )
    except IntegrationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/{business_id}/integrations/connections/{connection_id}")
def update_connection_endpoint(
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    payload: ConnectionUpdatePayload,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        return update_connection(
            db,
            business_id=business_id,
            connection_id=connection_id,
            user_id=current_user.id,
            **payload.model_dump(exclude_unset=True),
        )
    except IntegrationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{business_id}/integrations/connections/{connection_id}/test")
def test_connection_endpoint(
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    current_user: CurrentUser,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        return test_connectivity(db, business_id=business_id, connection_id=connection_id, user_id=current_user.id)
    except IntegrationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{business_id}/integrations/connections/{connection_id}/sync")
def sync_connection_endpoint(
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    current_user: CurrentUser,
    job_type: str = Query(default="manual"),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    try:
        return trigger_sync(
            db,
            business_id=business_id,
            connection_id=connection_id,
            user_id=current_user.id,
            job_type=job_type,
        )
    except IntegrationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{business_id}/integrations/connections/{connection_id}/webhooks")
async def webhook_ingest_endpoint(
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    request: Request,
    event_type: str = Query(default="sales.created"),
    x_idempotency_key: str | None = Header(default=None),
    x_dajis_signature: str | None = Header(default=None),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager")),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Webhook body must be valid JSON.") from exc
    idem_key = x_idempotency_key or str(payload.get("idempotency_key") or uuid.uuid4())
    try:
        return ingest_webhook_payload(
            db,
            business_id=business_id,
            connection_id=connection_id,
            event_type=event_type,
            idempotency_key=idem_key,
            payload=payload,
            raw_body=raw_body,
            signature_header=x_dajis_signature,
        )
    except IntegrationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except IntegrationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.get("/{business_id}/integrations/sync-jobs")
def read_sync_jobs(
    business_id: uuid.UUID,
    connection_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return {"jobs": list_sync_jobs(db, business_id=business_id, connection_id=connection_id, limit=limit)}


@router.get("/{business_id}/integrations/health")
def read_integrations_health(
    business_id: uuid.UUID,
    membership: BusinessMembership = Depends(require_business_roles("owner", "manager", "analyst", "viewer")),
    db: Session = Depends(get_db),
):
    return get_integration_health_summary(db, business_id=business_id)
