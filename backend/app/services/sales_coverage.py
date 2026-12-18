from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import SalesCoverageDeclaration


class SalesCoverageAlreadyRevokedError(Exception):
    pass


def create_sales_coverage_declaration(
    db: Session,
    *,
    business_id: UUID,
    start_date,
    end_date,
    business_timezone: str,
    declared_by_user_id: UUID,
    declaration_note: str | None,
) -> SalesCoverageDeclaration:
    declaration = SalesCoverageDeclaration(
        business_id=business_id,
        start_date=start_date,
        end_date=end_date,
        business_timezone=business_timezone,
        declared_by_user_id=declared_by_user_id,
        declaration_note=declaration_note,
    )
    db.add(declaration)
    db.commit()
    db.refresh(declaration)
    return declaration


def list_sales_coverage_declarations(
    db: Session,
    *,
    business_id: UUID,
) -> list[SalesCoverageDeclaration]:
    statement = (
        select(SalesCoverageDeclaration)
        .where(SalesCoverageDeclaration.business_id == business_id)
        .order_by(
            SalesCoverageDeclaration.declared_at.desc(),
            SalesCoverageDeclaration.id.desc(),
        )
    )
    return list(db.scalars(statement).all())


def revoke_sales_coverage_declaration(
    db: Session,
    *,
    business_id: UUID,
    declaration_id: UUID,
    revoked_by_user_id: UUID,
    reason: str,
) -> SalesCoverageDeclaration | None:
    statement = (
        select(SalesCoverageDeclaration)
        .where(
            SalesCoverageDeclaration.business_id == business_id,
            SalesCoverageDeclaration.id == declaration_id,
        )
        .with_for_update()
    )

    declaration = db.execute(statement).scalar_one_or_none()

    if declaration is None:
        return None

    if declaration.revoked_at is not None:
        raise SalesCoverageAlreadyRevokedError

    declaration.revoked_by_user_id = revoked_by_user_id
    declaration.revoked_at = datetime.now(timezone.utc)
    declaration.revocation_reason = reason

    db.commit()
    db.refresh(declaration)
    return declaration


def merge_date_ranges(ranges: list[tuple[date, date]]) -> list[tuple[date, date]]:
    """Merge overlapping or consecutive inclusive date ranges."""
    if not ranges:
        return []

    ordered = sorted(ranges)
    merged = []

    current_start, current_end = ordered[0]

    for next_start, next_end in ordered[1:]:
        if next_start <= current_end + timedelta(days=1):
            current_end = max(current_end, next_end)
        else:
            merged.append((current_start, current_end))
            current_start, current_end = next_start, next_end

    merged.append((current_start, current_end))
    return merged


def get_sales_coverage_summary(
    db: Session,
    *,
    business_id: UUID,
    business_timezone: str,
    start_date: date,
    end_date: date,
) -> dict:
    """
    Calculate owner-declared sales coverage for an inclusive date range.

    Only active declarations recorded under the current business timezone
    count toward coverage. Revoked and timezone-mismatched declarations
    remain in audit history but cannot establish current coverage.
    """
    declarations = list(
        db.scalars(
            select(SalesCoverageDeclaration)
            .where(
                SalesCoverageDeclaration.business_id == business_id,
                SalesCoverageDeclaration.revoked_at.is_(None),
            )
            .order_by(
                SalesCoverageDeclaration.start_date,
                SalesCoverageDeclaration.end_date,
            )
        ).all()
    )

    active_count = len(declarations)
    timezone_mismatch_count = sum(
        declaration.business_timezone != business_timezone
        for declaration in declarations
    )

    matching = [
        declaration
        for declaration in declarations
        if declaration.business_timezone == business_timezone
        and declaration.end_date >= start_date
        and declaration.start_date <= end_date
    ]

    clipped_ranges = [
        (
            max(declaration.start_date, start_date),
            min(declaration.end_date, end_date),
        )
        for declaration in matching
    ]

    merged = merge_date_ranges(clipped_ranges)

    missing = []
    cursor = start_date

    for covered_start, covered_end in merged:
        if cursor < covered_start:
            missing.append(
                (cursor, covered_start - timedelta(days=1))
            )

        cursor = max(cursor, covered_end + timedelta(days=1))

    if cursor <= end_date:
        missing.append((cursor, end_date))

    return {
        "business_id": business_id,
        "business_timezone": business_timezone,
        "requested_start_date": start_date,
        "requested_end_date": end_date,
        "is_complete": len(missing) == 0,
        "active_declaration_count": active_count,
        "declarations_used_count": len(matching),
        "timezone_mismatch_count": timezone_mismatch_count,
        "covered_ranges": [
            {"start_date": start, "end_date": end}
            for start, end in merged
        ],
        "missing_ranges": [
            {"start_date": start, "end_date": end}
            for start, end in missing
        ],
    }
