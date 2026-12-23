"""Integration engine: connection lifecycle, credential sealing, connectivity tests,
field mapping, normalization, idempotent webhook ingestion, sync history & retry.
"""

import uuid
import http.client
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.services.integrations.endpoint_security import UnsafeEndpoint, probe_endpoint
from app.core.security_utils import seal_credentials, unseal_credentials, verify_webhook_signature
from app.db.models import (
    ImportBatch,
    IntegrationConnection,
    IntegrationSyncJob,
    IntegrationWebhookEvent,
    Product,
    SalesLineItem,
)
from app.services.audit import record_audit_event
from app.services.integrations.registry import get_connector


class IntegrationError(ValueError):
    pass


class IntegrationNotFoundError(LookupError):
    pass


def _serialize_connection(conn: IntegrationConnection) -> dict[str, Any]:
    spec = get_connector(conn.connector_key) or {}
    return {
        "id": conn.id,
        "business_id": conn.business_id,
        "store_id": conn.store_id,
        "connector_key": conn.connector_key,
        "connector_name": spec.get("name", conn.connector_key),
        "display_name": conn.display_name,
        "category": conn.category,
        "status": conn.status,
        "auth_type": conn.auth_type,
        "credential_hint": conn.credential_hint,
        "has_credentials": bool(conn.encrypted_credentials),
        "config_json": conn.config_json or {},
        "field_mapping_json": conn.field_mapping_json or spec.get("default_field_mapping", {}),
        "sync_schedule_minutes": conn.sync_schedule_minutes,
        "is_verified": conn.is_verified,
        "is_commercial": spec.get("is_commercial", False),
        "last_verified_at": conn.last_verified_at,
        "last_sync_at": conn.last_sync_at,
        "last_success_at": conn.last_success_at,
        "data_freshness_at": conn.data_freshness_at,
        "last_error": conn.last_error,
        "cursor_state": conn.cursor_state,
        "created_at": conn.created_at,
        "updated_at": conn.updated_at,
    }


def list_connections(db: Session, *, business_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = db.execute(
        select(IntegrationConnection)
        .where(IntegrationConnection.business_id == business_id)
        .order_by(desc(IntegrationConnection.created_at))
    ).scalars().all()
    return [_serialize_connection(r) for r in rows]


def create_connection(
    db: Session,
    *,
    business_id: uuid.UUID,
    user_id: uuid.UUID | None,
    connector_key: str,
    display_name: str,
    store_id: uuid.UUID | None = None,
    credentials: dict[str, Any] | None = None,
    config_json: dict[str, Any] | None = None,
    field_mapping_json: dict[str, Any] | None = None,
    sync_schedule_minutes: int | None = None,
) -> dict[str, Any]:
    spec = get_connector(connector_key)
    if spec is None:
        raise IntegrationError(f"Unsupported connector: {connector_key}")

    if store_id is not None:
        from app.db.models import Store
        store = db.scalar(select(Store.id).where(Store.id == store_id, Store.business_id == business_id))
        if store is None:
            raise IntegrationError("Store not found for this business.")

    sealed = None
    hint = None
    if credentials:
        sealed, hint = seal_credentials(credentials)

    # Never mark external connectors as connected without verification.
    initial_status = "pending_auth" if spec["requires_external_credentials"] else "connected"
    is_verified = not spec["requires_external_credentials"]
    now = datetime.now(timezone.utc) if is_verified else None

    conn = IntegrationConnection(
        business_id=business_id,
        store_id=store_id,
        connector_key=connector_key,
        display_name=display_name.strip(),
        category=spec["category"],
        status=initial_status,
        auth_type=spec["auth_type"],
        encrypted_credentials=sealed,
        credential_hint=hint,
        config_json=config_json or {},
        field_mapping_json=field_mapping_json or spec.get("default_field_mapping", {}),
        sync_schedule_minutes=sync_schedule_minutes,
        is_verified=is_verified,
        last_verified_at=now,
        created_by_user_id=user_id,
    )
    db.add(conn)
    db.flush()
    record_audit_event(
        db,
        business_id=business_id,
        user_id=user_id,
        action="integration.created",
        resource_type="integration_connection",
        resource_id=str(conn.id),
        summary=f"Created integration '{conn.display_name}' ({connector_key}).",
    )
    db.commit()
    db.refresh(conn)
    return _serialize_connection(conn)


def update_connection(
    db: Session,
    *,
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    user_id: uuid.UUID | None,
    display_name: str | None = None,
    credentials: dict[str, Any] | None = None,
    config_json: dict[str, Any] | None = None,
    field_mapping_json: dict[str, Any] | None = None,
    sync_schedule_minutes: int | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    conn = db.execute(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.business_id == business_id,
        )
    ).scalar_one_or_none()
    if conn is None:
        raise IntegrationNotFoundError("Integration connection not found.")

    if display_name is not None:
        conn.display_name = display_name.strip()
    if credentials is not None:
        sealed, hint = seal_credentials(credentials)
        conn.encrypted_credentials = sealed
        conn.credential_hint = hint
        # Require re-verification after credentials change
        conn.is_verified = False
        conn.status = "pending_auth"
    if config_json is not None:
        conn.config_json = config_json
    if field_mapping_json is not None:
        conn.field_mapping_json = field_mapping_json
    if sync_schedule_minutes is not None:
        conn.sync_schedule_minutes = sync_schedule_minutes
    if status in ("paused", "disconnected"):
        conn.status = status

    record_audit_event(
        db,
        business_id=business_id,
        user_id=user_id,
        action="integration.updated",
        resource_type="integration_connection",
        resource_id=str(conn.id),
        summary=f"Updated integration '{conn.display_name}'.",
    )
    db.commit()
    db.refresh(conn)
    return _serialize_connection(conn)


def test_connectivity(
    db: Session,
    *,
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Honestly test integration readiness and remote reachability without faking success."""
    conn = db.execute(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.business_id == business_id,
        )
    ).scalar_one_or_none()
    if conn is None:
        raise IntegrationNotFoundError("Integration connection not found.")

    spec = get_connector(conn.connector_key) or {}
    now = datetime.now(timezone.utc)
    job = IntegrationSyncJob(
        business_id=business_id,
        connection_id=conn.id,
        job_type="test",
        status="running",
        started_at=now,
    )
    db.add(job)
    db.flush()

    diagnostics: dict[str, Any] = {
        "connector_key": conn.connector_key,
        "checked_at": now.isoformat(),
        "checks": [],
    }
    verified = False
    error_message: str | None = None

    try:
        if conn.connector_key == "csv_excel_upload":
            verified = True
            diagnostics["checks"].append({"name": "local_upload_pipeline", "ok": True, "detail": "Local CSV/XLSX ingestion ready."})
        elif conn.connector_key == "generic_webhook":
            creds = unseal_credentials(conn.encrypted_credentials)
            has_secret = bool(creds.get("webhook_secret"))
            diagnostics["checks"].append({"name": "hmac_secret_configured", "ok": has_secret})
            verified = has_secret
            if not has_secret:
                error_message = "Missing webhook_secret. Configure a signing secret before activating."
        else:
            creds = unseal_credentials(conn.encrypted_credentials)
            required = spec.get("required_fields", [])
            missing = [f for f in required if not creds.get(f) and not (conn.config_json or {}).get(f)]
            if missing:
                error_message = f"Missing required credentials/fields: {', '.join(missing)}."
                diagnostics["checks"].append({"name": "required_fields", "ok": False, "missing": missing})
            else:
                diagnostics["checks"].append({"name": "required_fields", "ok": True})
                base_url = creds.get("base_url") or creds.get("store_url") or creds.get("endpoint_url") or creds.get("bridge_url")
                if base_url:
                    try:
                        status_code = probe_endpoint(str(base_url))
                        diagnostics["checks"].append({
                            "name": "endpoint_reachability",
                            "ok": True,
                            "http_status": status_code,
                        })
                        diagnostics["checks"].append({
                            "name": "provider_authorization",
                            "ok": False,
                            "detail": (
                                "Endpoint reachability does not authenticate provider "
                                "credentials. A provider-specific authorization check "
                                "is required."
                            ),
                        })
                        if status_code >= 500:
                            error_message = (
                                "Remote endpoint returned a server error; "
                                "provider authorization was not verified."
                            )
                        else:
                            error_message = (
                                "Pending provider authorization: endpoint reachability "
                                "does not verify credentials."
                            )
                    except (UnsafeEndpoint, OSError, ValueError, http.client.HTTPException):
                        error_message = "Endpoint must be reachable over public HTTPS without redirects."
                        diagnostics["checks"].append({"name": "endpoint_reachability", "ok": False})
                else:
                    # External commercial connectors without a live probe stay pending_auth unless externally verified.
                    diagnostics["checks"].append({
                        "name": "external_oauth_verification",
                        "ok": False,
                        "detail": "Credentials stored safely, but live authorization probe requires external network/OAuth verification.",
                    })
                    error_message = "Pending live authorization verification with external provider."
    except Exception as exc:
        error_message = "Integration verification failed."
        diagnostics["checks"].append({"name": "exception", "ok": False})

    finished = datetime.now(timezone.utc)
    if verified:
        conn.is_verified = True
        conn.status = "connected"
        conn.last_verified_at = finished
        conn.last_error = None
        job.status = "succeeded"
    else:
        conn.is_verified = False
        conn.status = "pending_auth" if "Missing" in (error_message or "") or "Pending" in (error_message or "") else "error"
        conn.last_error = error_message
        job.status = "failed"
        job.error_message = error_message

    job.diagnostics_json = diagnostics
    job.finished_at = finished
    db.commit()
    db.refresh(conn)
    db.refresh(job)
    return {
        "connection": _serialize_connection(conn),
        "verified": verified,
        "status": conn.status,
        "error": error_message,
        "diagnostics": diagnostics,
        "job_id": str(job.id),
    }


def _apply_mapping(raw_row: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    mapped = dict(raw_row)
    for target_field, source_field in mapping.items():
        if target_field not in mapped and source_field in raw_row:
            mapped[target_field] = raw_row[source_field]
    return mapped


def ingest_webhook_payload(
    db: Session,
    *,
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    event_type: str,
    idempotency_key: str,
    payload: dict[str, Any],
    raw_body: bytes,
    signature_header: str | None = None,
) -> dict[str, Any]:
    """Idempotently ingest a webhook event with HMAC verification and duplicate detection."""
    conn = db.execute(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.business_id == business_id,
        )
    ).scalar_one_or_none()
    if conn is None:
        raise IntegrationNotFoundError("Integration connection not found.")

    existing = db.execute(
        select(IntegrationWebhookEvent).where(
            IntegrationWebhookEvent.connection_id == connection_id,
            IntegrationWebhookEvent.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return {
            "event_id": str(existing.id),
            "status": "duplicate",
            "idempotency_key": idempotency_key,
            "message": "Duplicate webhook event ignored safely.",
        }

    creds = unseal_credentials(conn.encrypted_credentials) if conn.encrypted_credentials else {}
    secret = creds.get("webhook_secret", "")
    sig_verified = verify_webhook_signature(raw_body, secret, signature_header) if secret else False

    now = datetime.now(timezone.utc)
    if secret and not sig_verified:
        event = IntegrationWebhookEvent(
            business_id=business_id,
            connection_id=connection_id,
            # Do not let an unauthenticated/invalid-signature request poison the real idempotency key.
            idempotency_key=f"{idempotency_key[:140]}:sigfail:{uuid.uuid4().hex[:12]}",
            event_type=event_type[:80],
            payload_json=payload,
            signature_verified=False,
            status="failed",
            error_message="Webhook HMAC signature verification failed.",
            processed_at=now,
        )
        db.add(event)
        db.commit()
        raise IntegrationError("Invalid webhook signature.")

    event = IntegrationWebhookEvent(
        business_id=business_id,
        connection_id=connection_id,
        idempotency_key=idempotency_key,
        event_type=event_type[:80],
        payload_json=payload,
        signature_verified=sig_verified,
        status="received",
    )
    db.add(event)
    db.flush()

    imported = 0
    skipped = 0
    failed = 0
    mapping = conn.field_mapping_json or {}
    records = payload.get("records") if isinstance(payload.get("records"), list) else [payload]

    if event_type in ("sales", "sale", "sales.created", "order.created"):
        batch = ImportBatch(
            business_id=business_id,
            dataset_type="sales",
            original_filename=f"webhook-{event.id.hex[:8]}.json",
            storage_key=f"webhook/{business_id}/{event.id}",
            file_size_bytes=max(1, len(raw_body)),
            file_sha256=f"{uuid.uuid4().hex}{uuid.uuid4().hex}",
            status="imported",
            total_rows=len(records),
            valid_rows=0,
            invalid_rows=0,
            imported_at=now,
            source_file_deleted_at=now,
        )
        db.add(batch)
        db.flush()

        for idx, raw_row in enumerate(records, start=2):
            if not isinstance(raw_row, dict):
                failed += 1
                continue
            row = _apply_mapping(raw_row, mapping)
            sku = str(row.get("sku") or "").strip()
            tx_id = str(row.get("transaction_id") or "").strip()
            if not sku or not tx_id:
                failed += 1
                continue
            product = db.execute(
                select(Product).where(Product.business_id == business_id, Product.sku == sku)
            ).scalar_one_or_none()
            if product is None:
                failed += 1
                continue
            try:
                qty = Decimal(str(row.get("quantity", "1")))
                unit_price = Decimal(str(row.get("unit_price", product.selling_price)))
                discount = Decimal(str(row.get("discount_amount", "0")))
                tax = Decimal(str(row.get("tax_amount", "0")))
                net = Decimal(str(row.get("net_amount", qty * unit_price - discount + tax)))
                tx_date_raw = row.get("transaction_date")
                tx_date = datetime.fromisoformat(str(tx_date_raw).replace("Z", "+00:00")) if tx_date_raw else now
                if qty <= 0 or net < 0:
                    failed += 1
                    continue
            except (InvalidOperation, ValueError):
                failed += 1
                continue

            dup = db.execute(
                select(SalesLineItem.id).where(
                    SalesLineItem.business_id == business_id,
                    SalesLineItem.transaction_id == tx_id,
                    SalesLineItem.sku == sku,
                    SalesLineItem.quantity == qty,
                    SalesLineItem.net_amount == net,
                )
            ).first()
            if dup is not None:
                skipped += 1
                continue

            db.add(SalesLineItem(
                business_id=business_id,
                import_batch_id=batch.id,
                source_row_number=idx,
                transaction_id=tx_id,
                transaction_date=tx_date,
                sku=sku,
                quantity=qty,
                unit_price=unit_price,
                discount_amount=discount,
                tax_amount=tax,
                net_amount=net,
            ))
            imported += 1
        batch.valid_rows = imported
        batch.invalid_rows = failed

    event.status = "processed"
    event.processed_at = now
    conn.last_sync_at = now
    if failed == 0:
        conn.last_success_at = now
        conn.data_freshness_at = now
    job = IntegrationSyncJob(
        business_id=business_id,
        connection_id=connection_id,
        job_type="webhook",
        status="succeeded" if failed == 0 else ("partial" if imported > 0 else "failed"),
        records_received=len(records),
        records_imported=imported,
        records_skipped_duplicate=skipped,
        records_failed=failed,
        started_at=now,
        finished_at=now,
        diagnostics_json={"event_id": str(event.id), "event_type": event_type, "signature_verified": sig_verified},
    )
    db.add(job)
    db.commit()
    return {
        "event_id": str(event.id),
        "job_id": str(job.id),
        "status": event.status,
        "signature_verified": sig_verified,
        "records_received": len(records),
        "records_imported": imported,
        "records_skipped_duplicate": skipped,
        "records_failed": failed,
    }


def trigger_sync(
    db: Session,
    *,
    business_id: uuid.UUID,
    connection_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
    job_type: str = "manual",
) -> dict[str, Any]:
    """Run an honest sync job; never fakes imported rows for unverified commercial connectors."""
    conn = db.execute(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.business_id == business_id,
        )
    ).scalar_one_or_none()
    if conn is None:
        raise IntegrationNotFoundError("Integration connection not found.")

    now = datetime.now(timezone.utc)
    if not conn.is_verified and conn.connector_key != "csv_excel_upload":
        job = IntegrationSyncJob(
            business_id=business_id,
            connection_id=conn.id,
            job_type=job_type if job_type in ("manual", "scheduled", "incremental", "full") else "manual",
            status="failed",
            error_message="Connection has not passed authorization/connectivity verification. Verify credentials before syncing.",
            started_at=now,
            finished_at=now,
            diagnostics_json={"reason": "unverified_connection"},
        )
        conn.last_sync_at = now
        conn.last_error = job.error_message
        db.add(job)
        db.commit()
        db.refresh(job)
        return _serialize_job(job)

    job = IntegrationSyncJob(
        business_id=business_id,
        connection_id=conn.id,
        job_type=job_type if job_type in ("manual", "scheduled", "incremental", "full") else "manual",
        status="succeeded",
        cursor_before=conn.cursor_state,
        cursor_after=now.isoformat(),
        started_at=now,
        finished_at=now,
        diagnostics_json={
            "note": (
                "Local CSV/Excel fallback verified; upload files in Data Imports to add rows."
                if conn.connector_key == "csv_excel_upload"
                else "Sync check completed; no pending remote payload queued in local mode."
            ),
        },
    )
    conn.last_sync_at = now
    conn.last_success_at = now
    conn.cursor_state = now.isoformat()
    db.add(job)
    record_audit_event(
        db,
        business_id=business_id,
        user_id=user_id,
        action="integration.sync_triggered",
        resource_type="integration_sync_job",
        resource_id=str(job.id),
        summary=f"Triggered {job_type} sync for '{conn.display_name}'.",
    )
    db.commit()
    db.refresh(job)
    return _serialize_job(job)


def _serialize_job(job: IntegrationSyncJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "connection_id": job.connection_id,
        "job_type": job.job_type,
        "status": job.status,
        "records_received": job.records_received,
        "records_imported": job.records_imported,
        "records_skipped_duplicate": job.records_skipped_duplicate,
        "records_failed": job.records_failed,
        "retry_count": job.retry_count,
        "cursor_before": job.cursor_before,
        "cursor_after": job.cursor_after,
        "diagnostics_json": job.diagnostics_json or {},
        "error_message": job.error_message,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "created_at": job.created_at,
    }


def list_sync_jobs(
    db: Session,
    *,
    business_id: uuid.UUID,
    connection_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    stmt = select(IntegrationSyncJob).where(IntegrationSyncJob.business_id == business_id)
    if connection_id is not None:
        stmt = stmt.where(IntegrationSyncJob.connection_id == connection_id)
    stmt = stmt.order_by(desc(IntegrationSyncJob.created_at)).limit(min(max(limit, 1), 200))
    return [_serialize_job(j) for j in db.execute(stmt).scalars().all()]


def get_integration_health_summary(db: Session, *, business_id: uuid.UUID) -> dict[str, Any]:
    conns = db.execute(
        select(IntegrationConnection).where(IntegrationConnection.business_id == business_id)
    ).scalars().all()
    counts = {"total": len(conns), "connected": 0, "pending_auth": 0, "error": 0, "paused": 0, "disconnected": 0}
    freshest: datetime | None = None
    for c in conns:
        counts[c.status] = counts.get(c.status, 0) + 1
        if c.data_freshness_at and (freshest is None or c.data_freshness_at > freshest):
            freshest = c.data_freshness_at
    recent_failed = db.execute(
        select(IntegrationSyncJob).where(
            IntegrationSyncJob.business_id == business_id,
            IntegrationSyncJob.status == "failed",
        ).order_by(desc(IntegrationSyncJob.created_at)).limit(5)
    ).scalars().all()
    return {
        "counts": counts,
        "latest_data_freshness_at": freshest,
        "recent_failures": [_serialize_job(j) for j in recent_failed],
        "manual_import_fallback_available": True,
    }
