from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


AssistantRole = Literal["user", "assistant"]
AssistantSource = Literal[
    "sales",
    "inventory",
    "customer",
    "sentiment",
    "availability",
    "predictive",
    "market",
    "decisions",
]


class AssistantConversationCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        return cleaned


class AssistantConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class AssistantMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty.")
        return cleaned


class AssistantMessageRead(BaseModel):
    id: UUID
    role: AssistantRole
    content: str
    created_at: datetime
    sources: list[AssistantSource] = Field(default_factory=list)
    model: str | None = None
    context_generated_at: datetime | None = None
    data_quality_status: str | None = None
