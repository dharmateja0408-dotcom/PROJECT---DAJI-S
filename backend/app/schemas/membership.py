import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, field_validator


AssignableRole = Literal["manager", "analyst", "viewer"]


class MembershipCreate(BaseModel):
    email: EmailStr
    role: AssignableRole

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().casefold()


class MembershipRoleUpdate(BaseModel):
    role: AssignableRole


class MembershipRead(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: Literal["owner", "manager", "analyst", "viewer"]
    is_active: bool
    created_at: datetime
