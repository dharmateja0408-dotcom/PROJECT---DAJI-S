import hashlib
import logging
import uuid
from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.permissions import require_business_roles
from app.db.models import (
    Business,
    BusinessMembership,
    ImportBatch,
    ImportIssue,
)
from app.db.session import get_db
from app.schemas.imports import (
    ImportBatchDetailRead,
    ImportBatchSummaryRead,
    ImportConfirmationRead,
    ImportBatchRead,
    ImportIssueRead,
    ImportPreviewRowRead,
)
from app.services.ingestion.importer import import_validated_batch
from app.services.ingestion.file_storage import (
    EmptyFileError,
    FileStorageError,
    FileTooLargeError,
    StoredUpload,
    UnsupportedFileTypeError,
    delete_stored_file,
    get_stored_file_path,
    save_upload_file,
)
from app.services.ingestion.parsers import (
    DatasetParseError,
    open_parsed_file,
)
from app.services.ingestion.validators import (
    ValidationIssue,
    ValidationResult,
    validate_dataset,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/businesses",
    tags=["Business Data Imports"],
)

ALLOWED_DATASET_TYPES = {
    "products",
    "sales",
    "inventory",
    "availability",
    "feedback",
}


def _cleanup_stored_upload(
    business_id: uuid.UUID,
    stored_upload: StoredUpload | None,
) -> None:
    if stored_upload is None:
        return

    try:
        delete_stored_file(
            business_id=business_id,
            storage_key=stored_upload.storage_key,
        )
    except FileStorageError:
        logger.exception(
            "Failed to clean up an uncommitted upload for business %s",
            business_id,
        )


def _issue_response(issue: ValidationIssue) -> ImportIssueRead:
    return ImportIssueRead(
        row_number=issue.row_number,
        column_name=issue.column_name,
        severity=issue.severity,
        issue_code=issue.issue_code,
        message=issue.message,
    )


def _build_response(
    batch: ImportBatch,
    validation: ValidationResult | None,
    file_error: ValidationIssue | None,
) -> ImportBatchRead:
    if validation is None:
        issues = [_issue_response(file_error)] if file_error else []
        headers = []
        error_count = 1 if file_error else 0
        warning_count = 0
        issues_truncated = False
        can_import = False
        preview_rows = []
    else:
        issues = [
            _issue_response(issue)
            for issue in validation.issues
        ]
        headers = list(validation.headers)
        error_count = validation.error_count
        warning_count = validation.warning_count
        issues_truncated = validation.issues_truncated
        can_import = validation.can_import
        preview_rows = [
            ImportPreviewRowRead(
                source_row_number=row["source_row_number"],
                data=row["data"],
                has_errors=row["has_errors"],
            )
            for row in validation.preview_rows
        ]

    return ImportBatchRead(
        id=batch.id,
        dataset_type=batch.dataset_type,
        original_filename=batch.original_filename,
        file_size_bytes=batch.file_size_bytes,
        file_sha256=batch.file_sha256,
        status=batch.status,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        invalid_rows=batch.invalid_rows,
        created_at=batch.created_at,
        headers=headers,
        error_count=error_count,
        warning_count=warning_count,
        issues_truncated=issues_truncated,
        can_import=can_import,
        issues=issues,
        preview_rows=preview_rows,
    )


@router.post(
    "/{business_id}/imports",
    response_model=ImportBatchRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_business_import(
    business_id: uuid.UUID,
    dataset_type: str = Form(...),
    file: UploadFile = File(...),
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst")
    ),
    db: Session = Depends(get_db),
):
    """
    Upload, parse and validate a CSV/XLSX business dataset.

    Only import metadata and validation issues are persisted here.
    Actual retail records require a separate confirmation operation.
    """
    normalized_dataset_type = dataset_type.strip().casefold()

    if normalized_dataset_type not in ALLOWED_DATASET_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Invalid dataset type. Choose products, sales, "
                "inventory, availability or feedback."
            ),
        )

    stored_upload: StoredUpload | None = None
    database_commit_completed = False

    try:
        stored_upload = await save_upload_file(
            upload=file,
            business_id=business_id,
        )

        duplicate = db.execute(
            select(ImportBatch.id).where(
                ImportBatch.business_id == business_id,
                ImportBatch.file_sha256 == stored_upload.file_sha256,
            )
        ).scalar_one_or_none()

        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "This exact file has already been uploaded "
                    "to this business."
                ),
            )

        business = db.get(Business, business_id)

        if business is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Business not found.",
            )

        validation: ValidationResult | None = None
        file_error: ValidationIssue | None = None

        stored_path = get_stored_file_path(
            business_id=business_id,
            storage_key=stored_upload.storage_key,
        )

        try:
            with open_parsed_file(stored_path) as parsed_table:
                validation = validate_dataset(
                    dataset_type=normalized_dataset_type,
                    table=parsed_table,
                    business_timezone=business.timezone,
                )

        except DatasetParseError as exc:
            # Preserve the original file and create an invalid batch so
            # the user can see why parsing failed.
            file_error = ValidationIssue(
                row_number=None,
                column_name=None,
                severity="error",
                issue_code="file_parse_error",
                message=str(exc),
            )

        if validation is None:
            batch_status = "invalid"
            total_rows = 0
            valid_rows = 0
            invalid_rows = 0
            issue_records = [file_error]
        else:
            batch_status = (
                "validated" if validation.can_import else "invalid"
            )
            total_rows = validation.total_rows
            valid_rows = validation.valid_rows
            invalid_rows = validation.invalid_rows
            issue_records = list(validation.issues)

        batch = ImportBatch(
            business_id=business_id,
            uploaded_by_user_id=membership.user_id,
            dataset_type=normalized_dataset_type,
            original_filename=stored_upload.original_filename,
            storage_key=stored_upload.storage_key,
            file_size_bytes=stored_upload.file_size_bytes,
            file_sha256=stored_upload.file_sha256,
            status=batch_status,
            total_rows=total_rows,
            valid_rows=valid_rows,
            invalid_rows=invalid_rows,
        )

        db.add(batch)
        db.flush()

        for issue in issue_records:
            if issue is None:
                continue

            db.add(
                ImportIssue(
                    batch_id=batch.id,
                    row_number=issue.row_number,
                    column_name=(
                        issue.column_name[:128]
                        if issue.column_name
                        else None
                    ),
                    severity=issue.severity,
                    issue_code=issue.issue_code,
                    message=issue.message,
                )
            )

        db.commit()
        database_commit_completed = True
        db.refresh(batch)

        return _build_response(
            batch=batch,
            validation=validation,
            file_error=file_error,
        )

    except FileTooLargeError as exc:
        db.rollback()
        _cleanup_stored_upload(business_id, stored_upload)
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds the 20 MB upload limit.",
        ) from exc

    except UnsupportedFileTypeError as exc:
        db.rollback()
        _cleanup_stored_upload(business_id, stored_upload)
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only CSV and XLSX files are supported.",
        ) from exc

    except EmptyFileError as exc:
        db.rollback()
        _cleanup_stored_upload(business_id, stored_upload)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        ) from exc

    except HTTPException:
        db.rollback()
        _cleanup_stored_upload(business_id, stored_upload)
        raise

    except IntegrityError as exc:
        db.rollback()
        _cleanup_stored_upload(business_id, stored_upload)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The upload conflicts with an existing import record.",
        ) from exc

    except FileStorageError as exc:
        db.rollback()
        _cleanup_stored_upload(business_id, stored_upload)
        logger.exception("Private upload storage failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The file could not be stored securely.",
        ) from exc

    except Exception:
        db.rollback()

        if not database_commit_completed:
            _cleanup_stored_upload(business_id, stored_upload)

        logger.exception(
            "Unexpected error while creating an import batch."
        )
        raise

    finally:
        await file.close()


@router.post(
    "/{business_id}/imports/{batch_id}/confirm",
    response_model=ImportConfirmationRead,
    status_code=status.HTTP_200_OK,
)
def confirm_business_import(
    business_id: uuid.UUID,
    batch_id: uuid.UUID,
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst")
    ),
    db: Session = Depends(get_db),
):
    """
    Revalidate and atomically import a previously validated batch.

    A database row lock prevents two requests from confirming the same
    batch simultaneously. All retail rows and the imported status are
    committed together.
    """
    batch = db.execute(
        select(ImportBatch)
        .where(
            ImportBatch.id == batch_id,
            ImportBatch.business_id == business_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Import batch not found.",
        )

    if batch.status != "validated":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only validated import batches can be confirmed.",
        )

    business = db.get(Business, business_id)
    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    def persist_failure(
        issue_code: str,
        message: str,
        severity: str = "error",
    ) -> None:
        batch.status = "failed"
        db.add(
            ImportIssue(
                batch_id=batch.id,
                row_number=None,
                column_name=None,
                severity=severity,
                issue_code=issue_code,
                message=message,
            )
        )
        db.commit()

    # Verify the exact private file originally validated at upload time.
    try:
        stored_path = get_stored_file_path(
            business_id=business_id,
            storage_key=batch.storage_key,
        )

        if not stored_path.is_file():
            raise OSError("Stored upload is missing.")

        if stored_path.stat().st_size != batch.file_size_bytes:
            raise OSError("Stored upload size has changed.")

        digest = hashlib.sha256()

        with stored_path.open("rb") as source:
            for chunk in iter(
                lambda: source.read(1024 * 1024),
                b"",
            ):
                digest.update(chunk)

        if digest.hexdigest() != batch.file_sha256:
            raise OSError("Stored upload fingerprint has changed.")

    except (FileStorageError, OSError):
        persist_failure(
            "stored_file_integrity_error",
            "The original uploaded file is missing or has changed. "
            "Upload the dataset again.",
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Stored file verification failed. Upload the dataset again.",
        )

    try:
        execution = import_validated_batch(
            db=db,
            batch=batch,
            file_path=stored_path,
            business_timezone=business.timezone,
        )

        validation = execution.validation

        if (
            not validation.can_import
            or validation.total_rows != batch.total_rows
            or validation.valid_rows != batch.valid_rows
            or validation.invalid_rows != batch.invalid_rows
        ):
            batch.status = "invalid"

            batch.total_rows = validation.total_rows
            batch.valid_rows = validation.valid_rows
            batch.invalid_rows = validation.invalid_rows

            for issue in validation.issues:
                db.add(
                    ImportIssue(
                        batch_id=batch.id,
                        row_number=issue.row_number,
                        column_name=issue.column_name,
                        severity=issue.severity,
                        issue_code=issue.issue_code,
                        message=issue.message,
                    )
                )

            db.commit()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The stored file no longer passes validation. "
                    "Review the import issues and upload a corrected file."
                ),
            )

        if execution.has_conflicts:
            batch.status = "failed"

            for issue in execution.conflict_issues:
                db.add(
                    ImportIssue(
                        batch_id=batch.id,
                        row_number=issue.row_number,
                        column_name=issue.column_name,
                        severity=issue.severity,
                        issue_code=issue.issue_code,
                        message=issue.message,
                    )
                )

            db.commit()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The dataset conflicts with existing business records. "
                    "Review the import issues before uploading a corrected file."
                ),
            )

        if execution.inserted_rows != batch.total_rows:
            raise RuntimeError(
                "Imported row count does not match the validated row count."
            )

        batch.status = "imported"
        batch.imported_at = datetime.now(timezone.utc)

        # One commit: retail records and the imported status succeed together.
        db.commit()
        db.refresh(batch)

    except HTTPException:
        raise

    except IntegrityError as exc:
        db.rollback()
        logger.exception(
            "Database conflict while confirming import batch %s",
            batch_id,
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "A database constraint prevented this import. "
                "No partial records were committed."
            ),
        ) from exc

    except Exception:
        db.rollback()
        logger.exception(
            "Unexpected error while confirming import batch %s",
            batch_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The import could not be completed. No partial records were committed.",
        )

    # File cleanup happens only after the retail-data transaction succeeds.
    # The marker is committed separately so an interrupted cleanup can be retried.
    try:
        delete_stored_file(
            business_id=business_id,
            storage_key=batch.storage_key,
        )

        batch.source_file_deleted_at = datetime.now(timezone.utc)
        db.commit()

    except FileStorageError:
        db.rollback()
        logger.exception(
            "Import succeeded but private file cleanup failed for batch %s",
            batch_id,
        )

    except Exception:
        db.rollback()
        logger.exception(
            "Import succeeded but cleanup tracking failed for batch %s",
            batch_id,
        )

    return ImportConfirmationRead(
        id=batch.id,
        dataset_type=batch.dataset_type,
        status=batch.status,
        imported_rows=execution.inserted_rows,
        imported_at=batch.imported_at,
    )


@router.get(
    "/{business_id}/imports",
    response_model=list[ImportBatchSummaryRead],
)
def list_business_imports(
    business_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst", "viewer")
    ),
    db: Session = Depends(get_db),
):
    """List paginated import history for an authorized business member."""
    return db.execute(
        select(ImportBatch)
        .where(ImportBatch.business_id == business_id)
        .order_by(
            ImportBatch.created_at.desc(),
            ImportBatch.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).scalars().all()


@router.get(
    "/{business_id}/imports/{batch_id}",
    response_model=ImportBatchDetailRead,
)
def get_business_import(
    business_id: uuid.UUID,
    batch_id: uuid.UUID,
    membership: BusinessMembership = Depends(
        require_business_roles("owner", "manager", "analyst", "viewer")
    ),
    db: Session = Depends(get_db),
):
    """Get business-scoped import details and saved validation issues."""
    batch = db.execute(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.business_id == business_id,
        )
    ).scalar_one_or_none()

    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Import batch not found.",
        )

    issues = db.execute(
        select(ImportIssue)
        .where(ImportIssue.batch_id == batch_id)
        .order_by(
            ImportIssue.row_number.asc().nulls_first(),
            ImportIssue.created_at.asc(),
            ImportIssue.id.asc(),
        )
        .limit(5_000)
    ).scalars().all()

    error_count = db.scalar(
        select(func.count())
        .select_from(ImportIssue)
        .where(
            ImportIssue.batch_id == batch_id,
            ImportIssue.severity == "error",
        )
    ) or 0

    warning_count = db.scalar(
        select(func.count())
        .select_from(ImportIssue)
        .where(
            ImportIssue.batch_id == batch_id,
            ImportIssue.severity == "warning",
        )
    ) or 0

    return ImportBatchDetailRead(
        id=batch.id,
        dataset_type=batch.dataset_type,
        original_filename=batch.original_filename,
        file_size_bytes=batch.file_size_bytes,
        status=batch.status,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        invalid_rows=batch.invalid_rows,
        created_at=batch.created_at,
        imported_at=batch.imported_at,
        file_sha256=batch.file_sha256,
        error_count=error_count,
        warning_count=warning_count,
        issues=[
            ImportIssueRead(
                row_number=issue.row_number,
                column_name=issue.column_name,
                severity=issue.severity,
                issue_code=issue.issue_code,
                message=issue.message,
            )
            for issue in issues
        ],
    )
