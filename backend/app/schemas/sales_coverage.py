from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SalesCoverageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    declaration_note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        return self

    @field_validator("declaration_note", mode="before")
    @classmethod
    def normalize_note(cls, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class SalesCoverageRevoke(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def normalize_reason(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value


class SalesCoverageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    business_id: UUID
    start_date: date
    end_date: date
    business_timezone: str
    declared_by_user_id: UUID | None
    declared_at: datetime
    declaration_note: str | None
    revoked_by_user_id: UUID | None
    revoked_at: datetime | None
    revocation_reason: str | None


class SalesCoverageRangeRead(BaseModel):
    start_date: date
    end_date: date


class SalesCoverageSummaryRead(BaseModel):
    business_id: UUID
    business_timezone: str
    requested_start_date: date
    requested_end_date: date
    is_complete: bool
    active_declaration_count: int
    declarations_used_count: int
    timezone_mismatch_count: int
    covered_ranges: list[SalesCoverageRangeRead]
    missing_ranges: list[SalesCoverageRangeRead]
