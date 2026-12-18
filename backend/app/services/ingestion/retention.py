from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import ImportBatch, ImportIssue
from app.services.ingestion.file_storage import (
    FileStorageError,
    delete_stored_file,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CleanupResult:
    candidates: int
    files_deleted: int
    files_already_missing: int
    expired_batches: int
    failed: int
    dry_run: bool


def cleanup_expired_import_files(
    db: Session,
    *,
    storage_root: Path | None = None,
    retention_days: int = 30,
    now: datetime | None = None,
    limit: int = 500,
    dry_run: bool = False,
) -> CleanupResult:
    """
    Clean source files for imported batches or batches past retention.

    Non-imported batch metadata and retail records are preserved.
    Row locks prevent cleanup from racing with import confirmation.
    """
    if retention_days < 1:
        raise ValueError("Retention period must be at least one day.")

    if limit < 1 or limit > 10_000:
        raise ValueError("Cleanup limit must be between 1 and 10,000.")

    current_time = now or datetime.now(timezone.utc)

    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Cleanup timestamp must be timezone-aware.")

    current_time = current_time.astimezone(timezone.utc)
    cutoff = current_time - timedelta(days=retention_days)

    statement = (
        select(ImportBatch)
        .where(
            ImportBatch.source_file_deleted_at.is_(None),
            or_(
                ImportBatch.status == "imported",
                ImportBatch.created_at <= cutoff,
            ),
        )
        .order_by(ImportBatch.created_at.asc(), ImportBatch.id.asc())
        .limit(limit)
    )

    if not dry_run:
        statement = statement.with_for_update(skip_locked=True)

    batches = db.execute(statement).scalars().all()

    candidates = len(batches)

    if dry_run:
        return CleanupResult(
            candidates=candidates,
            files_deleted=0,
            files_already_missing=0,
            expired_batches=sum(
                batch.status != "imported"
                and batch.created_at <= cutoff
                for batch in batches
            ),
            failed=0,
            dry_run=True,
        )

    files_deleted = 0
    files_already_missing = 0
    expired_batches = 0
    failed = 0

    for batch in batches:
        is_expired = (
            batch.status != "imported"
            and batch.created_at <= cutoff
        )

        try:
            removed = delete_stored_file(
                business_id=batch.business_id,
                storage_key=batch.storage_key,
                storage_root=storage_root,
            )
        except FileStorageError:
            failed += 1
            logger.exception(
                "Could not clean source file for import batch %s",
                batch.id,
            )
            continue

        if removed:
            files_deleted += 1
        else:
            files_already_missing += 1

        batch.source_file_deleted_at = current_time

        if is_expired:
            expired_batches += 1

            # A validated batch can no longer be confirmed after its
            # original source file expires.
            if batch.status in {"uploaded", "validated"}:
                batch.status = "failed"

            db.add(
                ImportIssue(
                    batch_id=batch.id,
                    row_number=None,
                    column_name=None,
                    severity="warning",
                    issue_code="source_file_retention_expired",
                    message=(
                        "The original source file was removed after the "
                        "configured retention period. Import history and "
                        "any previously imported business records were retained."
                    ),
                )
            )

    try:
        db.commit()
    except Exception:
        db.rollback()
        # If filesystem deletion succeeded but the transaction failed,
        # a later run will recognize the missing file and mark it deleted.
        raise

    return CleanupResult(
        candidates=candidates,
        files_deleted=files_deleted,
        files_already_missing=files_already_missing,
        expired_batches=expired_batches,
        failed=failed,
        dry_run=False,
    )
