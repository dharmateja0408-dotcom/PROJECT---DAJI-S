from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.services.ingestion.parsers import ParsedTable


MAX_PREVIEW_ROWS = 20
MAX_RECORDED_ISSUES = 5_000


@dataclass(frozen=True)
class FieldRule:
    kind: str
    required: bool = False
    max_length: int | None = None
    precision: int = 14
    scale: int = 0
    minimum: Decimal | None = None
    minimum_inclusive: bool = True
    maximum: Decimal | None = None
    default: Any = None


@dataclass(frozen=True)
class DatasetSchema:
    fields: dict[str, FieldRule]
    required_columns: tuple[str, ...]
    unique_key: tuple[str, ...] = ()


@dataclass(frozen=True)
class ValidationIssue:
    row_number: int | None
    column_name: str | None
    severity: str
    issue_code: str
    message: str


@dataclass(frozen=True)
class ValidationResult:
    dataset_type: str
    headers: tuple[str, ...]
    total_rows: int
    valid_rows: int
    invalid_rows: int
    error_count: int
    warning_count: int
    issues: tuple[ValidationIssue, ...]
    issues_truncated: bool
    preview_rows: tuple[dict[str, Any], ...]

    @property
    def can_import(self) -> bool:
        return (
            self.total_rows > 0
            and self.invalid_rows == 0
            and self.error_count == 0
        )


def _decimal_rule(
    *,
    required: bool = False,
    scale: int = 2,
    minimum: str = "0",
    minimum_inclusive: bool = True,
    default: Any = None,
) -> FieldRule:
    return FieldRule(
        kind="decimal",
        required=required,
        precision=14,
        scale=scale,
        minimum=Decimal(minimum),
        minimum_inclusive=minimum_inclusive,
        default=default,
    )


DATASET_SCHEMAS: dict[str, DatasetSchema] = {
    "products": DatasetSchema(
        fields={
            "sku": FieldRule("string", required=True, max_length=100),
            "product_name": FieldRule("string", required=True, max_length=255),
            "category": FieldRule("string", max_length=120),
            "unit": FieldRule("string", max_length=30, default="each"),
            "selling_price": _decimal_rule(required=True, scale=2),
            "cost_price": _decimal_rule(scale=2),
            "reorder_level": _decimal_rule(scale=3),
            "supplier_lead_time_days": FieldRule(
                "integer",
                minimum=Decimal("0"),
                maximum=Decimal("3650"),
            ),
        },
        required_columns=("sku", "product_name", "selling_price"),
        unique_key=("sku",),
    ),
    "sales": DatasetSchema(
        fields={
            "transaction_id": FieldRule(
                "string", required=True, max_length=120
            ),
            "transaction_date": FieldRule(
                "datetime", required=True
            ),
            "sku": FieldRule("string", required=True, max_length=100),
            "quantity": _decimal_rule(
                required=True,
                scale=3,
                minimum="0",
                minimum_inclusive=False,
            ),
            "unit_price": _decimal_rule(required=True, scale=2),
            "discount_amount": _decimal_rule(
                scale=2,
                default=Decimal("0"),
            ),
            "tax_amount": _decimal_rule(
                scale=2,
                default=Decimal("0"),
            ),
            "net_amount": _decimal_rule(required=True, scale=2),
        },
        required_columns=(
            "transaction_id",
            "transaction_date",
            "sku",
            "quantity",
            "unit_price",
            "net_amount",
        ),
        unique_key=(
            "transaction_id",
            "transaction_date",
            "sku",
            "quantity",
            "unit_price",
            "discount_amount",
            "tax_amount",
            "net_amount",
        ),
    ),
    "inventory": DatasetSchema(
        fields={
            "snapshot_date": FieldRule("date", required=True),
            "sku": FieldRule("string", required=True, max_length=100),
            "quantity_on_hand": _decimal_rule(required=True, scale=3),
            "reorder_level": _decimal_rule(scale=3),
            "unit_cost": _decimal_rule(scale=2),
        },
        required_columns=(
            "snapshot_date",
            "sku",
            "quantity_on_hand",
        ),
        unique_key=("sku", "snapshot_date"),
    ),
    "availability": DatasetSchema(
        fields={
            "availability_date": FieldRule("date", required=True),
            "sku": FieldRule("string", required=True, max_length=100),
            "observed_minutes": FieldRule(
                "integer",
                required=True,
                minimum=Decimal("1"),
                maximum=Decimal("1440"),
            ),
            "available_minutes": FieldRule(
                "integer",
                required=True,
                minimum=Decimal("0"),
                maximum=Decimal("1440"),
            ),
            "observation_complete": FieldRule(
                "boolean",
                required=True,
            ),
            "source_note": FieldRule("string", max_length=500),
        },
        required_columns=(
            "availability_date",
            "sku",
            "observed_minutes",
            "available_minutes",
            "observation_complete",
        ),
        unique_key=("sku", "availability_date"),
    ),
    "feedback": DatasetSchema(
        fields={
            "feedback_id": FieldRule(
                "string", required=True, max_length=120
            ),
            "submitted_at": FieldRule("datetime", required=True),
            "rating": FieldRule(
                "integer",
                required=True,
                minimum=Decimal("1"),
                maximum=Decimal("5"),
            ),
            "review_text": FieldRule("string", required=True),
            "channel": FieldRule("string", max_length=80),
        },
        required_columns=(
            "feedback_id",
            "submitted_at",
            "rating",
            "review_text",
        ),
        unique_key=("feedback_id",),
    ),
}


def normalize_header(value: object) -> str:
    """Normalize header casing, whitespace and common separators."""
    if value is None:
        return ""

    text = str(value).strip().casefold()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _is_empty(value: object) -> bool:
    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def _convert_decimal(value: object, rule: FieldRule) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Value must be a valid decimal number.")

    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Value must be a valid decimal number.") from None

    if not result.is_finite():
        raise ValueError("Value must be a finite decimal number.")

    max_integer_digits = rule.precision - rule.scale
    maximum_absolute = Decimal(10) ** max_integer_digits

    if abs(result) >= maximum_absolute:
        raise ValueError("Value exceeds the supported numeric precision.")

    quantum = Decimal(1).scaleb(-rule.scale)

    try:
        quantized = result.quantize(quantum)
    except InvalidOperation:
        raise ValueError("Value exceeds the supported numeric precision.") from None

    if result != quantized:
        raise ValueError(
            f"Value supports at most {rule.scale} decimal places."
        )

    if rule.minimum is not None:
        if rule.minimum_inclusive and result < rule.minimum:
            raise ValueError("Value is below the permitted minimum.")
        if not rule.minimum_inclusive and result <= rule.minimum:
            raise ValueError("Value must be greater than zero.")

    if rule.maximum is not None and result > rule.maximum:
        raise ValueError("Value exceeds the permitted maximum.")

    return result


def _convert_datetime(value: object, business_timezone: ZoneInfo) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, date):
        result = datetime.combine(value, time.min)
    else:
        text = str(value).strip()

        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"

        try:
            result = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(
                "Value must be a valid ISO 8601 date or datetime."
            ) from None

    # Excel datetimes and timezone-free ISO strings are interpreted in
    # the business's configured timezone, never in the server timezone.
    if result.tzinfo is None:
        result = result.replace(tzinfo=business_timezone)

    return result


def _convert_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError("Value must be an ISO 8601 date (YYYY-MM-DD).") from None


def _convert_value(
    value: object,
    rule: FieldRule,
    business_timezone: ZoneInfo,
) -> object:
    if _is_empty(value):
        if rule.required:
            raise ValueError("Required value is missing.")
        return rule.default

    if rule.kind == "string":
        if isinstance(value, bool):
            raise ValueError("Value must be text.")

        result = str(value).strip()

        if not result:
            if rule.required:
                raise ValueError("Required value is missing.")
            return rule.default

        if rule.max_length is not None and len(result) > rule.max_length:
            raise ValueError(
                f"Value exceeds the maximum length of {rule.max_length} characters."
            )

        return result

    if rule.kind == "decimal":
        return _convert_decimal(value, rule)

    if rule.kind == "integer":
        result = _convert_decimal(value, rule)
        if result != result.to_integral_value():
            raise ValueError("Value must be a whole number.")
        return int(result)

    if rule.kind == "boolean":
        if isinstance(value, bool):
            return value

        normalized = str(value).strip().casefold()

        if normalized in {"true", "1", "yes", "y"}:
            return True

        if normalized in {"false", "0", "no", "n"}:
            return False

        raise ValueError(
            "Value must be true/false, yes/no or 1/0."
        )

    if rule.kind == "datetime":
        return _convert_datetime(value, business_timezone)

    if rule.kind == "date":
        return _convert_date(value)

    raise ValueError("Unsupported field type.")


def _preview_value(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def validate_dataset(
    dataset_type: str,
    table: ParsedTable,
    business_timezone: str = "UTC",
    preview_limit: int = MAX_PREVIEW_ROWS,
    max_issues: int = MAX_RECORDED_ISSUES,
) -> ValidationResult:
    """
    Validate a parsed retail dataset without writing business records.

    Only issue metadata is retained. Original cell values are not copied
    into issue messages. Preview values are limited to preview_limit rows.
    """
    normalized_type = dataset_type.strip().casefold()

    if normalized_type not in DATASET_SCHEMAS:
        raise ValueError("Unsupported dataset type.")

    if preview_limit < 0 or max_issues < 0:
        raise ValueError("Preview and issue limits cannot be negative.")

    preview_limit = min(preview_limit, MAX_PREVIEW_ROWS)

    try:
        timezone = ZoneInfo(business_timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError("Invalid business timezone.") from exc

    schema = DATASET_SCHEMAS[normalized_type]
    issues: list[ValidationIssue] = []
    error_count = 0
    warning_count = 0
    issues_truncated = False

    def add_issue(
        *,
        row_number: int | None,
        column_name: str | None,
        severity: str,
        code: str,
        message: str,
    ) -> None:
        nonlocal error_count, warning_count, issues_truncated

        if severity == "error":
            error_count += 1
        else:
            warning_count += 1

        if len(issues) < max_issues:
            issues.append(
                ValidationIssue(
                    row_number=row_number,
                    column_name=column_name,
                    severity=severity,
                    issue_code=code,
                    message=message,
                )
            )
        else:
            issues_truncated = True

    headers = tuple(normalize_header(header) for header in table.headers)
    header_positions: dict[str, int] = {}
    header_has_errors = False

    for index, normalized_header in enumerate(headers):
        original_header = str(table.headers[index])

        if not normalized_header:
            add_issue(
                row_number=1,
                column_name=None,
                severity="error",
                code="empty_header",
                message="Column header cannot be empty.",
            )
            header_has_errors = True
            continue

        if normalized_header in header_positions:
            add_issue(
                row_number=1,
                column_name=normalized_header,
                severity="error",
                code="duplicate_header",
                message="Column header is duplicated after normalization.",
            )
            header_has_errors = True
            continue

        header_positions[normalized_header] = index

        if normalized_header not in schema.fields:
            add_issue(
                row_number=1,
                column_name=normalized_header,
                severity="warning",
                code="unknown_column",
                message="Column is not used by this dataset and will be ignored.",
            )

    for required_column in schema.required_columns:
        if required_column not in header_positions:
            add_issue(
                row_number=1,
                column_name=required_column,
                severity="error",
                code="missing_required_column",
                message="Required column is missing.",
            )
            header_has_errors = True

    total_rows = 0
    valid_rows = 0
    invalid_rows = 0
    preview_rows: list[dict[str, Any]] = []
    seen_keys: set[tuple[object, ...]] = set()

    for parsed_row in table.rows:
        total_rows += 1
        row_has_errors = header_has_errors

        if len(parsed_row.values) != len(table.headers):
            add_issue(
                row_number=parsed_row.source_row_number,
                column_name=None,
                severity="error",
                code="row_column_count_mismatch",
                message="Data row has a different number of cells than the header.",
            )
            row_has_errors = True

        normalized: dict[str, object] = {}

        for column_name, rule in schema.fields.items():
            column_index = header_positions.get(column_name)

            if column_index is None:
                normalized[column_name] = rule.default
                continue

            raw_value = (
                parsed_row.values[column_index]
                if column_index < len(parsed_row.values)
                else None
            )

            try:
                normalized[column_name] = _convert_value(
                    raw_value,
                    rule,
                    timezone,
                )
            except ValueError as exc:
                add_issue(
                    row_number=parsed_row.source_row_number,
                    column_name=column_name,
                    severity="error",
                    code=f"invalid_{rule.kind}",
                    message=str(exc),
                )
                normalized[column_name] = None
                row_has_errors = True

        if normalized_type == "availability" and not row_has_errors:
            observed = normalized.get("observed_minutes")
            available = normalized.get("available_minutes")
            availability_date = normalized.get("availability_date")

            if isinstance(observed, int) and isinstance(available, int):
                if available > observed:
                    add_issue(
                        row_number=parsed_row.source_row_number,
                        column_name="available_minutes",
                        severity="error",
                        code="availability_exceeds_observed",
                        message=(
                            "available_minutes cannot exceed "
                            "observed_minutes."
                        ),
                    )
                    row_has_errors = True

            if (
                isinstance(availability_date, date)
                and availability_date > datetime.now(timezone).date()
            ):
                add_issue(
                    row_number=parsed_row.source_row_number,
                    column_name="availability_date",
                    severity="error",
                    code="future_availability_date",
                    message="Availability records cannot use a future business date.",
                )
                row_has_errors = True

        if schema.unique_key:
            key_values = tuple(
                normalized.get(field_name)
                for field_name in schema.unique_key
            )

            if all(value is not None for value in key_values):
                if key_values in seen_keys:
                    add_issue(
                        row_number=parsed_row.source_row_number,
                        column_name=schema.unique_key[0],
                        severity="error",
                        code="duplicate_row_key",
                        message="This record duplicates an earlier record in the same file.",
                    )
                    row_has_errors = True
                else:
                    seen_keys.add(key_values)

        if len(preview_rows) < preview_limit:
            preview_rows.append(
                {
                    "source_row_number": parsed_row.source_row_number,
                    "data": {
                        key: _preview_value(value)
                        for key, value in normalized.items()
                    },
                    "has_errors": row_has_errors,
                }
            )

        if row_has_errors:
            invalid_rows += 1
        else:
            valid_rows += 1

    if total_rows == 0:
        add_issue(
            row_number=None,
            column_name=None,
            severity="error",
            code="no_data_rows",
            message="Dataset must contain at least one non-empty data row.",
        )

    return ValidationResult(
        dataset_type=normalized_type,
        headers=headers,
        total_rows=total_rows,
        valid_rows=valid_rows,
        invalid_rows=invalid_rows,
        error_count=error_count,
        warning_count=warning_count,
        issues=tuple(issues),
        issues_truncated=issues_truncated,
        preview_rows=tuple(preview_rows),
    )


def iter_normalized_rows(
    dataset_type: str,
    table: ParsedTable,
    business_timezone: str = "UTC",
):
    """
    Yield (source_row_number, normalized_data) from a previously
    validated ParsedTable. The caller must keep the parser context open.
    """
    normalized_type = dataset_type.strip().casefold()

    if normalized_type not in DATASET_SCHEMAS:
        raise ValueError("Unsupported dataset type.")

    try:
        timezone = ZoneInfo(business_timezone)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError("Invalid business timezone.") from exc

    schema = DATASET_SCHEMAS[normalized_type]
    headers = tuple(normalize_header(item) for item in table.headers)

    if any(not header for header in headers):
        raise ValueError("Cannot normalize a dataset with empty headers.")

    if len(set(headers)) != len(headers):
        raise ValueError("Cannot normalize a dataset with duplicate headers.")

    positions = {
        header: index
        for index, header in enumerate(headers)
    }

    missing = [
        name for name in schema.required_columns
        if name not in positions
    ]
    if missing:
        raise ValueError("Dataset is missing required columns.")

    for parsed_row in table.rows:
        if len(parsed_row.values) != len(headers):
            raise ValueError("Dataset row has an invalid number of cells.")

        normalized = {}

        for name, rule in schema.fields.items():
            column_index = positions.get(name)

            raw_value = (
                parsed_row.values[column_index]
                if column_index is not None
                else None
            )

            normalized[name] = _convert_value(
                raw_value,
                rule,
                timezone,
            )

        yield parsed_row.source_row_number, normalized
