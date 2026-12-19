from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


LifecycleStatus = Literal["pending", "accepted", "dismissed", "completed"]
StoredLifecycleStatus = Literal["accepted", "dismissed", "completed"]


class DecisionStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: StoredLifecycleStatus
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note", mode="before")
    @classmethod
    def normalize_note(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value


class DecisionTrackingRead(BaseModel):
    business_id: UUID
    recommendation_id: str
    rule_id: str
    status: StoredLifecycleStatus
    note: str | None
    updated_at: datetime


class DecisionStatusEventRead(BaseModel):
    id: UUID
    from_status: LifecycleStatus | None
    to_status: StoredLifecycleStatus
    actor_user_id: UUID | None
    note: str | None
    created_at: datetime


class DecisionStatusHistoryRead(BaseModel):
    business_id: UUID
    recommendation_id: str
    current_status: StoredLifecycleStatus
    events: list[DecisionStatusEventRead]
