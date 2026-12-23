"""Portable database backup, integrity verification, and restore service.

Supports logical JSON snapshots scoped to a business (works on any environment
without requiring external pg_dump binaries) plus CLI pg_dump integration notes.
"""

import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    AlertRule,
    Business,
    CompetitorCandidate,
    CompetitorProductMatch,
    CustomerFeedback,
    CustomerRecord,
    CustomerTransaction,
    IntegrationConnection,
    InventoryMovement,
    InventorySnapshot,
    MarketCompetitor,
    MarketDataSource,
    PricingHistory,
    PricingScenario,
    Product,
    PurchaseOrder,
    SalesCoverageDeclaration,
    SalesLineItem,
    Store,
    Supplier,
)


# Business records only. Authentication, memberships, credentials, private
# conversations, webhook payloads, audit logs and uploaded file bytes are excluded.
from app.db.base import Base
from app.db import models as db_models
from sqlalchemy import Date, DateTime, Numeric, Uuid
import os
import tempfile
import re

_INCLUDED = frozenset("""
alert_rules business_alerts competitor_candidates competitor_product_mappings
competitor_product_matches customer_feedback customer_records customer_transactions
decision_recommendation_states decision_recommendation_events import_batches
inventory_movements inventory_snapshots market_competitors market_data_sources
market_observations owner_briefings pricing_history pricing_scenarios products
product_availability purchase_orders purchase_order_items sales_coverage_declarations
sales_line_items sentiment_analyses store_inventory_snapshots stores suppliers
""".split())
_MODELS = {m.local_table.name: m.class_ for m in Base.registry.mappers}
BACKUP_TABLES = [(t.name, _MODELS[t.name]) for t in Base.metadata.sorted_tables if t.name in _INCLUDED]
SCHEMA_VERSION = "3.0"

_manifest_names = {name for name, _ in BACKUP_TABLES}
if _manifest_names != _INCLUDED:
    raise RuntimeError("Backup manifest does not match the registered database tables.")

_missing_ownership = [
    name for name, model in BACKUP_TABLES
    if not hasattr(model, "business_id")
]
if _missing_ownership:
    raise RuntimeError(
        "Every included backup table must have business_id; "
        f"missing from: {', '.join(_missing_ownership)}"
    )

_backup_order = {name: index for index, (name, _) in enumerate(BACKUP_TABLES)}
for table_name, model in BACKUP_TABLES:
    for foreign_key in model.__table__.foreign_keys:
        parent_name = foreign_key.column.table.name
        if parent_name in _INCLUDED and _backup_order[parent_name] >= _backup_order[table_name]:
            raise RuntimeError(
                f"Backup restore order is invalid: {table_name} depends on {parent_name}."
            )



def _json_default(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def _row_to_dict(row: Any) -> dict[str, Any]:
    return {col.name: getattr(row, col.name) for col in row.__table__.columns}


def create_business_backup(
    db: Session,
    *,
    business_id: uuid.UUID,
    created_by_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Create a checksummed logical backup snapshot of a business's records."""
    business = db.get(Business, business_id)
    if business is None:
        raise ValueError("Business not found.")

    backup_dir: Path = settings.BACKUP_STORAGE_DIR
    backup_dir.mkdir(parents=True, exist_ok=True)

    tables_data: dict[str, list[dict[str, Any]]] = {}
    counts: dict[str, int] = {}

    for table_name, model in BACKUP_TABLES:
        statement = select(model).where(model.business_id == business_id)
        serialized = [_row_to_dict(r) for r in db.scalars(statement)]
        tables_data[table_name] = serialized
        counts[table_name] = len(serialized)

    created_at = datetime.now(timezone.utc)
    backup_id = f"dajis-{business_id.hex[:8]}-{created_at.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
    payload = {
        "schema_version": SCHEMA_VERSION,
        "backup_id": backup_id,
        "business_id": str(business_id),
        "business_name": business.name,
        "created_at": created_at.isoformat(),
        "created_by_user_id": str(created_by_user_id) if created_by_user_id else None,
        "counts": counts,
        "credentials_excluded": True,
        "tables": tables_data,
    }

    encoded = json.dumps(payload, default=_json_default, sort_keys=True, separators=(",", ":")).encode("utf-8")
    checksum = hashlib.sha256(encoded).hexdigest()

    file_path = backup_dir / f"{backup_id}.json"
    backup_dir.chmod(0o700)
    # Publish the JSON last. Readers never see a partially written backup.
    meta_path = backup_dir / f"{backup_id}.sha256"
    temporary = []
    try:
        for target, content in ((meta_path, f"{checksum}  {file_path.name}\n".encode()), (file_path, encoded)):
            fd, name = tempfile.mkstemp(dir=backup_dir, prefix=".pending-")
            temporary.append(name)
            with os.fdopen(fd, "wb") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, target)
    finally:
        for name in temporary:
            if os.path.exists(name):
                os.unlink(name)

    return {
        "backup_id": backup_id,
        "filename": file_path.name,
        "size_bytes": len(encoded),
        "sha256": checksum,
        "counts": counts,
        "total_records": sum(counts.values()),
        "created_at": created_at.isoformat(),
        "credentials_excluded": True,
        "storage_path": str(file_path.name),
    }


def list_business_backups(business_id: uuid.UUID) -> list[dict[str, Any]]:
    """List backups belonging strictly to the given business_id."""
    backup_dir: Path = settings.BACKUP_STORAGE_DIR
    if not backup_dir.exists():
        return []
    prefix = f"dajis-{business_id.hex[:8]}-"
    results: list[dict[str, Any]] = []
    for path in sorted(backup_dir.glob(f"{prefix}*.json"), reverse=True):
        try:
            raw = path.read_bytes()
            data = json.loads(raw.decode("utf-8"))
            if data.get("business_id") != str(business_id):
                continue
            checksum = hashlib.sha256(raw).hexdigest()
            results.append({
                "backup_id": data.get("backup_id", path.stem),
                "filename": path.name,
                "size_bytes": len(raw),
                "sha256": checksum,
                "counts": data.get("counts", {}),
                "total_records": sum(data.get("counts", {}).values()),
                "created_at": data.get("created_at"),
                "credentials_excluded": data.get("credentials_excluded", True),
            })
        except Exception:
            continue
    return results


def verify_business_backup(business_id: uuid.UUID, backup_id: str) -> dict[str, Any]:
    """Verify backup file existence, tenant ownership, JSON structure, and SHA-256 checksum."""
    safe_id = Path(backup_id).name
    if not safe_id.startswith(f"dajis-{business_id.hex[:8]}-"):
        raise ValueError("Backup not found for this business.")
    backup_dir: Path = settings.BACKUP_STORAGE_DIR
    file_path = backup_dir / f"{safe_id}.json"
    meta_path = backup_dir / f"{safe_id}.sha256"
    if not file_path.exists():
        raise ValueError("Backup file not found.")

    raw = file_path.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if not meta_path.is_file():
        raise ValueError("Backup checksum is missing.")
    match = re.fullmatch(r"([0-9a-f]{64})  " + re.escape(file_path.name) + r"\s*", meta_path.read_text(encoding="utf-8"))
    if not match or match.group(1) != actual_sha:
        raise ValueError("Backup checksum is invalid.")
    expected_sha = match.group(1)
    checksum_matched = True
    data = json.loads(raw.decode("utf-8"))
    if data.get("business_id") != str(business_id):
        raise ValueError("Backup ownership mismatch.")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported backup schema version.")
    tables, counts = data.get("tables"), data.get("counts")
    if not isinstance(tables, dict) or not isinstance(counts, dict) or set(tables) != _INCLUDED or set(counts) != _INCLUDED:
        raise ValueError("Backup table coverage is incomplete.")
    table_checks = {}
    for name, model in BACKUP_TABLES:
        rows = tables[name]
        if not isinstance(rows, list):
            raise ValueError("Invalid backup rows.")
        expected_columns = {column.name for column in model.__table__.columns}
        if (type(counts[name]) is not int or counts[name] < 0
                or len(rows) != counts[name]):
            raise ValueError("Backup row counts do not match.")
        for row in rows:
            if not isinstance(row, dict) or set(row) != expected_columns or not row.get("id"):
                raise ValueError(f"Invalid backup row structure in {name}.")
            if str(row.get("business_id")) != str(business_id):
                raise ValueError("Backup row ownership mismatch.")
            try:
                for column in model.__table__.columns:
                    _coerce_column(column, row[column.name])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Invalid backup value in {name}.") from exc
        table_checks[name] = {"expected": counts[name], "actual": len(rows), "ok": len(rows) == counts[name]}
    all_tables_ok = all(item["ok"] for item in table_checks.values())
    if not all_tables_ok:
        raise ValueError("Backup row counts do not match.")

    return {
        "backup_id": safe_id,
        "valid": bool(all_tables_ok and (checksum_matched is not False)),
        "checksum_matched": checksum_matched,
        "sha256": actual_sha,
        "expected_sha256": expected_sha,
        "schema_version": data.get("schema_version"),
        "created_at": data.get("created_at"),
        "table_checks": table_checks,
        "total_records": sum(len(rows) for rows in tables.values()),
    }


def _coerce_column(col: Any, value: Any) -> Any:
    if value is None:
        return None
    if isinstance(col.type, Uuid) and isinstance(value, str):
        return uuid.UUID(value)
    if isinstance(col.type, DateTime) and isinstance(value, str):
        return datetime.fromisoformat(value)
    if isinstance(col.type, Date) and isinstance(value, str):
        return date.fromisoformat(value)
    if isinstance(col.type, Numeric) and isinstance(value, str):
        return Decimal(value)
    type_name = col.type.__class__.__name__.lower()
    if "uuid" in type_name and isinstance(value, str):
        return uuid.UUID(value)
    if type_name == "datetime" and isinstance(value, str):
        return datetime.fromisoformat(value)
    if type_name == "date" and isinstance(value, str):
        return date.fromisoformat(value)
    if "numeric" in type_name and isinstance(value, str):
        return Decimal(value)
    return value


def restore_business_backup_dry_run_or_apply(
    db: Session,
    *,
    business_id: uuid.UUID,
    backup_id: str,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Validate and optionally restore missing rows from a verified backup snapshot."""
    verification = verify_business_backup(business_id, backup_id)
    if not verification["valid"]:
        raise ValueError("Backup integrity verification failed; restore aborted.")

    file_path = settings.BACKUP_STORAGE_DIR / f"{verification['backup_id']}.json"
    data = json.loads(file_path.read_text(encoding="utf-8"))
    tables = data.get("tables", {})

    restored_counts: dict[str, int] = {}
    skipped_existing: dict[str, int] = {}

    for table_name, model in BACKUP_TABLES:
        rows = tables.get(table_name, [])
        restored = 0
        skipped = 0
        for row_dict in rows:
            row_id = uuid.UUID(row_dict["id"]) if "id" in row_dict and row_dict["id"] else None
            if row_id is not None:
                existing = db.get(model, row_id)
                if existing is not None:
                    if str(existing.business_id) != str(business_id):
                        raise ValueError("Existing record ownership mismatch; restore aborted.")
                    skipped += 1
                    continue
            coerced = {
                col.name: _coerce_column(col, row_dict.get(col.name))
                for col in model.__table__.columns
                if col.name in row_dict
            }
            coerced["business_id"] = business_id
            if not dry_run:
                db.add(model(**coerced))
            restored += 1
        if not dry_run:
            db.flush()
        restored_counts[table_name] = restored
        skipped_existing[table_name] = skipped

    # The caller owns the transaction. The API commits restored rows
    # together with the corresponding audit event.
    return {
        "backup_id": verification["backup_id"],
        "dry_run": dry_run,
        "valid": True,
        "would_restore" if dry_run else "restored": restored_counts,
        "skipped_existing": skipped_existing,
        "total_would_restore" if dry_run else "total_restored": sum(restored_counts.values()),
    }
