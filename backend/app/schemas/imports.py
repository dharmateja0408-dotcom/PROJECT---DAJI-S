from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ImportIssueRead(BaseModel):
    row_number: int | None
    column_name: str | None
    severity: str
    issue_code: str
    message: str


class ImportPreviewRowRead(BaseModel):
    source_row_number: int
    data: dict[str, Any]
    has_errors: bool


class ImportBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_type: str
    original_filename: str
    file_size_bytes: int
    file_sha256: str
    status: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    created_at: datetime

    headers: list[str] = Field(default_factory=list)
    error_count: int = 0
    warning_count: int = 0
    issues_truncated: bool = False
    can_import: bool = False
    issues: list[ImportIssueRead] = Field(default_factory=list)
    preview_rows: list[ImportPreviewRowRead] = Field(default_factory=list)


class ImportConfirmationRead(BaseModel):
    id: UUID
    dataset_type: str
    status: str
    imported_rows: int
    imported_at: datetime


class ImportBatchSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_type: str
    original_filename: str
    file_size_bytes: int
    status: str
    total_rows: int
    valid_rows: int
    invalid_rows: int
    created_at: datetime
    imported_at: datetime | None


class ImportBatchDetailRead(ImportBatchSummaryRead):
    file_sha256: str
    error_count: int
    warning_count: int
    issues: list[ImportIssueRead] = Field(default_factory=list)
