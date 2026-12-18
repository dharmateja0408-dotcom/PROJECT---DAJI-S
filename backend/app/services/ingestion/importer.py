from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.db.models import (
    CustomerFeedback,
    ImportBatch,
    InventorySnapshot,
    Product,
    ProductAvailability,
    SalesLineItem,
)
from app.services.ingestion.parsers import open_parsed_file
from app.services.ingestion.validators import (
    ValidationIssue,
    ValidationResult,
    iter_normalized_rows,
    validate_dataset,
)


INSERT_BATCH_SIZE = 500
QUERY_BATCH_SIZE = 500
MAX_PREFLIGHT_ISSUES = 5_000


@dataclass(frozen=True)
class ImportExecution:
    validation: ValidationResult
    inserted_rows: int
    conflict_issues: tuple[ValidationIssue, ...] = ()

    @property
    def has_conflicts(self) -> bool:
        return bool(self.conflict_issues)

    @property
    def can_complete(self) -> bool:
        return (
            self.validation.can_import
            and not self.has_conflicts
            and self.inserted_rows == self.validation.total_rows
        )


def _chunks(items: list[Any], size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _existing_product_skus(
    db: Session,
    business_id,
    skus: set[str],
) -> set[str]:
    existing: set[str] = set()

    values = sorted(skus)
    for chunk in _chunks(values, QUERY_BATCH_SIZE):
        result = db.execute(
            select(Product.sku).where(
                Product.business_id == business_id,
                Product.sku.in_(chunk),
            )
        ).scalars()

        existing.update(result)

    return existing


def _preflight_conflicts(
    db: Session,
    batch: ImportBatch,
    file_path: Path,
    business_timezone: str,
) -> tuple[ValidationIssue, ...]:
    dataset_type = batch.dataset_type

    sku_entries: list[tuple[int, str]] = []
    feedback_entries: list[tuple[int, str]] = []
    inventory_entries: list[tuple[int, str, Any]] = []
    availability_entries: list[tuple[int, str, Any]] = []
    sales_entries: list[tuple[int, tuple[Any, ...]]] = []

    with open_parsed_file(file_path) as table:
        for row_number, row in iter_normalized_rows(
            dataset_type,
            table,
            business_timezone,
        ):
            sku = row.get("sku")

            if dataset_type == "products":
                sku_entries.append((row_number, sku))

            elif dataset_type in {"sales", "inventory", "availability"}:
                sku_entries.append((row_number, sku))

                if dataset_type == "sales":
                    sales_entries.append(
                        (
                            row_number,
                            (
                                row["transaction_id"],
                                row["transaction_date"],
                                row["sku"],
                                row["quantity"],
                                row["unit_price"],
                                row["discount_amount"] or 0,
                                row["tax_amount"] or 0,
                                row["net_amount"],
                            ),
                        )
                    )

                if dataset_type == "inventory":
                    inventory_entries.append(
                        (row_number, sku, row["snapshot_date"])
                    )

                if dataset_type == "availability":
                    availability_entries.append(
                        (row_number, sku, row["availability_date"])
                    )

            elif dataset_type == "feedback":
                feedback_entries.append(
                    (row_number, row["feedback_id"])
                )

    conflicts: list[ValidationIssue] = []

    def add_conflict(
        row_number: int,
        column_name: str,
        issue_code: str,
        message: str,
    ) -> None:
        if len(conflicts) < MAX_PREFLIGHT_ISSUES:
            conflicts.append(
                ValidationIssue(
                    row_number=row_number,
                    column_name=column_name,
                    severity="error",
                    issue_code=issue_code,
                    message=message,
                )
            )

    if dataset_type == "products":
        existing = _existing_product_skus(
            db,
            batch.business_id,
            {sku for _, sku in sku_entries},
        )

        for row_number, sku in sku_entries:
            if sku in existing:
                add_conflict(
                    row_number,
                    "sku",
                    "existing_product_sku",
                    "This SKU already exists in the business product catalogue.",
                )

    elif dataset_type in {"sales", "inventory", "availability"}:
        required_skus = {sku for _, sku in sku_entries}

        existing = _existing_product_skus(
            db,
            batch.business_id,
            required_skus,
        )
        missing = required_skus - existing

        for row_number, sku in sku_entries:
            if sku in missing:
                add_conflict(
                    row_number,
                    "sku",
                    "unknown_product_sku",
                    "Referenced product does not exist in this business.",
                )

    elif dataset_type == "feedback":
        feedback_ids = {
            feedback_id for _, feedback_id in feedback_entries
        }
        existing_ids: set[str] = set()

        values = sorted(feedback_ids)
        for chunk in _chunks(values, QUERY_BATCH_SIZE):
            result = db.execute(
                select(CustomerFeedback.feedback_id).where(
                    CustomerFeedback.business_id == batch.business_id,
                    CustomerFeedback.feedback_id.in_(chunk),
                )
            ).scalars()
            existing_ids.update(result)

        for row_number, feedback_id in feedback_entries:
            if feedback_id in existing_ids:
                add_conflict(
                    row_number,
                    "feedback_id",
                    "existing_feedback_id",
                    "This feedback ID already exists in the business.",
                )

    if dataset_type == "sales" and sales_entries:
        sales_columns = (
            SalesLineItem.transaction_id,
            SalesLineItem.transaction_date,
            SalesLineItem.sku,
            SalesLineItem.quantity,
            SalesLineItem.unit_price,
            SalesLineItem.discount_amount,
            SalesLineItem.tax_amount,
            SalesLineItem.net_amount,
        )

        candidate_keys = sorted(
            {values for _, values in sales_entries}
        )
        existing_keys: set[tuple[Any, ...]] = set()

        for chunk in _chunks(candidate_keys, QUERY_BATCH_SIZE):
            result = db.execute(
                select(*sales_columns).where(
                    SalesLineItem.business_id == batch.business_id,
                    tuple_(*sales_columns).in_(chunk),
                )
            ).all()

            existing_keys.update(tuple(row) for row in result)

        for row_number, values in sales_entries:
            if values in existing_keys:
                add_conflict(
                    row_number,
                    "transaction_id",
                    "duplicate_sales_line",
                    "This exact sales line already exists in the business.",
                )

    if dataset_type == "inventory" and inventory_entries:
        pairs = sorted(
            {
                (sku, snapshot_date)
                for _, sku, snapshot_date in inventory_entries
            }
        )
        existing_pairs: set[tuple[str, Any]] = set()

        for chunk in _chunks(pairs, QUERY_BATCH_SIZE):
            result = db.execute(
                select(
                    InventorySnapshot.sku,
                    InventorySnapshot.snapshot_date,
                ).where(
                    InventorySnapshot.business_id == batch.business_id,
                    tuple_(
                        InventorySnapshot.sku,
                        InventorySnapshot.snapshot_date,
                    ).in_(chunk),
                )
            ).all()

            existing_pairs.update(result)

        for row_number, sku, snapshot_date in inventory_entries:
            if (sku, snapshot_date) in existing_pairs:
                add_conflict(
                    row_number,
                    "snapshot_date",
                    "existing_inventory_snapshot",
                    "An inventory snapshot already exists for this product and date.",
                )

    if dataset_type == "availability" and availability_entries:
        pairs = sorted({
            (sku, availability_date)
            for _, sku, availability_date in availability_entries
        })
        existing_pairs: set[tuple[str, Any]] = set()

        for chunk in _chunks(pairs, QUERY_BATCH_SIZE):
            result = db.execute(
                select(
                    ProductAvailability.sku,
                    ProductAvailability.availability_date,
                ).where(
                    ProductAvailability.business_id == batch.business_id,
                    tuple_(
                        ProductAvailability.sku,
                        ProductAvailability.availability_date,
                    ).in_(chunk),
                )
            ).all()
            existing_pairs.update(tuple(row) for row in result)

        for row_number, sku, availability_date in availability_entries:
            if (sku, availability_date) in existing_pairs:
                add_conflict(
                    row_number,
                    "availability_date",
                    "existing_product_availability",
                    "Availability evidence already exists for this product and date.",
                )

    return tuple(conflicts)


def _build_model(
    dataset_type: str,
    business_id,
    batch_id,
    row_number: int,
    row: dict[str, Any],
):
    common = {
        "business_id": business_id,
        "import_batch_id": batch_id,
        "source_row_number": row_number,
    }

    if dataset_type == "products":
        return Product(
            **common,
            sku=row["sku"],
            product_name=row["product_name"],
            category=row["category"],
            unit=row["unit"] or "each",
            selling_price=row["selling_price"],
            cost_price=row["cost_price"],
            reorder_level=row["reorder_level"],
            supplier_lead_time_days=row["supplier_lead_time_days"],
        )

    if dataset_type == "sales":
        return SalesLineItem(
            **common,
            transaction_id=row["transaction_id"],
            transaction_date=row["transaction_date"],
            sku=row["sku"],
            quantity=row["quantity"],
            unit_price=row["unit_price"],
            discount_amount=row["discount_amount"] or 0,
            tax_amount=row["tax_amount"] or 0,
            net_amount=row["net_amount"],
        )

    if dataset_type == "inventory":
        return InventorySnapshot(
            **common,
            snapshot_date=row["snapshot_date"],
            sku=row["sku"],
            quantity_on_hand=row["quantity_on_hand"],
            reorder_level=row["reorder_level"],
            unit_cost=row["unit_cost"],
        )

    if dataset_type == "availability":
        return ProductAvailability(
            **common,
            availability_date=row["availability_date"],
            sku=row["sku"],
            observed_minutes=row["observed_minutes"],
            available_minutes=row["available_minutes"],
            observation_complete=row["observation_complete"],
            source_note=row["source_note"],
        )

    if dataset_type == "feedback":
        return CustomerFeedback(
            **common,
            feedback_id=row["feedback_id"],
            submitted_at=row["submitted_at"],
            rating=row["rating"],
            review_text=row["review_text"],
            channel=row["channel"],
        )

    raise ValueError("Unsupported dataset type.")


def import_validated_batch(
    db: Session,
    batch: ImportBatch,
    file_path: Path,
    business_timezone: str,
) -> ImportExecution:
    """
    Revalidate a stored file, preflight business conflicts, then stage
    all retail records in the caller's transaction.

    This function never commits. The API endpoint owns commit/rollback.
    """
    with open_parsed_file(file_path) as table:
        validation = validate_dataset(
            dataset_type=batch.dataset_type,
            table=table,
            business_timezone=business_timezone,
        )

    if (
        not validation.can_import
        or validation.total_rows != batch.total_rows
        or validation.valid_rows != batch.valid_rows
        or validation.invalid_rows != batch.invalid_rows
    ):
        return ImportExecution(
            validation=validation,
            inserted_rows=0,
        )

    conflicts = _preflight_conflicts(
        db=db,
        batch=batch,
        file_path=file_path,
        business_timezone=business_timezone,
    )

    if conflicts:
        return ImportExecution(
            validation=validation,
            inserted_rows=0,
            conflict_issues=conflicts,
        )

    inserted_rows = 0
    pending: list[Any] = []

    with open_parsed_file(file_path) as table:
        for row_number, row in iter_normalized_rows(
            batch.dataset_type,
            table,
            business_timezone,
        ):
            pending.append(
                _build_model(
                    dataset_type=batch.dataset_type,
                    business_id=batch.business_id,
                    batch_id=batch.id,
                    row_number=row_number,
                    row=row,
                )
            )

            if len(pending) >= INSERT_BATCH_SIZE:
                db.add_all(pending)
                db.flush()
                inserted_rows += len(pending)
                pending.clear()

    if pending:
        db.add_all(pending)
        db.flush()
        inserted_rows += len(pending)

    return ImportExecution(
        validation=validation,
        inserted_rows=inserted_rows,
    )
