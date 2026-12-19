from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


SourceType = Literal["manual", "csv_upload", "public_api", "licensed_feed", "internal_reference"]
MatchMethod = Literal["manual", "exact_sku", "barcode", "normalized_name"]
VerificationStatus = Literal["unverified", "verified", "rejected"]


def _clean_optional(value):
    if isinstance(value, str):
        return value.strip() or None
    return value


class MarketCompetitorCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=150)
    website_url: HttpUrl | None = None
    city: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    country_code: str = Field(default="IN", min_length=2, max_length=2, pattern=r"^[A-Z]{2}$")
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if isinstance(value, str):
            value = " ".join(value.split())
        return value

    @field_validator("city", "region", "notes", mode="before")
    @classmethod
    def clean_optional(cls, value):
        return _clean_optional(value)


class MarketCompetitorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    business_id: UUID
    name: str
    website_url: str | None
    city: str | None
    region: str | None
    country_code: str
    notes: str | None
    is_active: bool
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class MarketDataSourceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=150)
    source_type: SourceType
    source_url: HttpUrl | None = None
    terms_url: HttpUrl | None = None
    attribution_text: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if isinstance(value, str):
            value = " ".join(value.split())
        return value

    @field_validator("attribution_text", "notes", mode="before")
    @classmethod
    def clean_optional(cls, value):
        return _clean_optional(value)


class MarketDataSourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    business_id: UUID
    name: str
    source_type: SourceType
    source_url: str | None
    terms_url: str | None
    attribution_text: str | None
    notes: str | None
    is_active: bool
    created_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class CompetitorProductMappingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    competitor_id: UUID
    local_sku: str = Field(min_length=1, max_length=100)
    competitor_sku: str = Field(min_length=1, max_length=120)
    competitor_product_name: str = Field(min_length=1, max_length=255)
    match_method: MatchMethod = "manual"
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("local_sku", "competitor_sku", "competitor_product_name", mode="before")
    @classmethod
    def clean_required_text(cls, value):
        if isinstance(value, str):
            value = " ".join(value.split())
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def clean_optional(cls, value):
        return _clean_optional(value)


class CompetitorProductMappingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    business_id: UUID
    competitor_id: UUID
    local_sku: str
    competitor_sku: str
    competitor_product_name: str
    match_method: MatchMethod
    notes: str | None
    created_by_user_id: UUID | None
    created_at: datetime


class MarketObservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mapping_id: UUID
    source_id: UUID
    observed_at: datetime
    observed_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency_code: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    price_unit: str = Field(min_length=1, max_length=30)
    is_promotion: bool = False
    promotion_description: str | None = Field(default=None, max_length=500)
    source_reference_url: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("observed_at")
    @classmethod
    def require_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("observed_at must include a timezone offset.")
        return value

    @field_validator("price_unit", mode="before")
    @classmethod
    def clean_price_unit(cls, value):
        if isinstance(value, str):
            return " ".join(value.split())
        return value

    @field_validator("promotion_description", "notes", mode="before")
    @classmethod
    def clean_optional(cls, value):
        return _clean_optional(value)

    @model_validator(mode="after")
    def validate_promotion(self):
        if self.is_promotion and not self.promotion_description:
            raise ValueError("promotion_description is required when is_promotion is true.")
        return self


class MarketObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    business_id: UUID
    competitor_id: UUID
    source_id: UUID
    mapping_id: UUID
    observed_at: datetime
    captured_at: datetime
    observed_price: Decimal
    currency_code: str
    price_unit: str
    is_promotion: bool
    promotion_description: str | None
    source_reference_url: str | None
    notes: str | None
    verification_status: VerificationStatus
    verified_by_user_id: UUID | None
    verified_at: datetime | None
    verification_note: str | None
    created_by_user_id: UUID | None


class MarketObservationVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["verified", "rejected"]
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note", mode="before")
    @classmethod
    def clean_note(cls, value):
        return _clean_optional(value)

    @model_validator(mode="after")
    def require_rejection_note(self):
        if self.status == "rejected" and not self.note:
            raise ValueError("A note is required when rejecting a market observation.")
        return self
