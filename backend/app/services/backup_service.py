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


BACKUP_TABLES = [
    ("stores", Store),
    ("suppliers", Supplier),
    ("alert_rules", AlertRule),
    ("products", Product),
    ("inventory_snapshots", InventorySnapshot),
    ("inventory_movements", InventoryMovement),
    ("sales_line_items", SalesLineItem),
    ("sales_coverage_declarations", SalesCoverageDeclaration),
    ("customer_feedback", CustomerFeedback),
    ("customer_records", CustomerRecord),
    ("customer_transactions", CustomerTransaction),
    ("pricing_history", PricingHistory),
    ("pricing_scenarios", PricingScenario),
    ("market_competitors", MarketCompetitor),
    ("market_data_sources", MarketDataSource),
    ("competitor_candidates", CompetitorCandidate),
    ("competitor_product_matches", CompetitorProductMatch),
    ("purchase_orders", PurchaseOrder),
]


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
        rows = db.execute(
            select(model).where(model.business_id == business_id)
        ).scalars().all()
        serialized = [_row_to_dict(r) for r in rows]
        tables_data[table_name] = serialized
        counts[table_name] = len(serialized)

    # Integration metadata exported WITHOUT encrypted credentials
    conn_rows = db.execute(
        select(IntegrationConnection).where(IntegrationConnection.business_id == business_id)
    ).scalars().all()
    safe_conns = []
    for c in conn_rows:
        d = _row_to_dict(c)
        d["encrypted_credentials"] = None
        safe_conns.append(d)
    tables_data["integration_connections_metadata"] = safe_conns
    counts["integration_connections_metadata"] = len(safe_conns)

    created_at = datetime.now(timezone.utc)
    backup_id = f"dajis-{business_id.hex[:8]}-{created_at.strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"
    payload = {
        "schema_version": "2.0",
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
    file_path.write_bytes(encoded)
    meta_path = backup_dir / f"{backup_id}.sha256"
    meta_path.write_text(f"{checksum}  {file_path.name}\n", encoding="utf-8")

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
    expected_sha = None
    checksum_matched = None
    if meta_path.exists():
        expected_sha = meta_path.read_text(encoding="utf-8").split()[0].strip()
        checksum_matched = actual_sha == expected_sha

    data = json.loads(raw.decode("utf-8"))
    if data.get("business_id") != str(business_id):
        raise ValueError("Backup ownership mismatch.")

    tables = data.get("tables", {})
    table_checks = {
        name: {
            "expected": data.get("counts", {}).get(name, 0),
            "actual": len(rows),
            "ok": len(rows) == data.get("counts", {}).get(name, 0),
        }
        for name, rows in tables.items()
    }
    all_tables_ok = all(item["ok"] for item in table_checks.values())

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
            if row_id is not None and db.get(model, row_id) is not None:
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
        restored_counts[table_name] = restored
        skipped_existing[table_name] = skipped

    if not dry_run:
        db.commit()

    return {
        "backup_id": verification["backup_id"],
        "dry_run": dry_run,
        "valid": True,
        "would_restore" if dry_run else "restored": restored_counts,
        "skipped_existing": skipped_existing,
        "total_would_restore" if dry_run else "total_restored": sum(restored_counts.values()),
    }
