import uuid
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator


class BusinessCreate(BaseModel):
    name: Annotated[str, Field(min_length=2, max_length=150)]

    business_type: Literal[
        "supermarket",
        "grocery_store",
    ] = "supermarket"

    timezone: Annotated[str, Field(min_length=1, max_length=80)] = (
        "Asia/Kolkata"
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Business name must contain at least 2 characters.")

        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        value = value.strip()

        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Invalid timezone.")

        return value


class BusinessRead(BaseModel):
    id: uuid.UUID
    name: str
    business_type: str
    timezone: str
    membership_role: Literal[
        "owner",
        "manager",
        "analyst",
        "viewer",
    ]
    created_at: datetime
