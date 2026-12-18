from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make the backend application importable when this script is executed directly.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.ingestion.retention import cleanup_expired_import_files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Clean expired DAJIS business import source files."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually delete eligible private source files.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=500,
        help="Maximum number of batches to process per run.",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        result = cleanup_expired_import_files(
            db,
            storage_root=settings.UPLOAD_STORAGE_DIR,
            retention_days=settings.UPLOAD_RETENTION_DAYS,
            limit=args.limit,
            dry_run=not args.apply,
        )

    mode = "DRY RUN" if result.dry_run else "APPLIED"

    print(f"DAJIS import cleanup: {mode}")
    print(f"Eligible batches: {result.candidates}")
    print(f"Files deleted: {result.files_deleted}")
    print(f"Files already missing: {result.files_already_missing}")
    print(f"Expired non-imported batches: {result.expired_batches}")
    print(f"Failed cleanup attempts: {result.failed}")

    if result.dry_run:
        print("No files or database records were changed.")
        print("Run with --apply to perform cleanup.")

    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
