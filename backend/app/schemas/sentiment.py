from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


SentimentLabel = Literal["positive", "neutral", "negative", "mixed"]
AspectSentiment = Literal["positive", "neutral", "negative"]
ConfidenceLevel = Literal["low", "medium", "high"]


class SentimentAspect(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect: str = Field(min_length=1, max_length=60)
    sentiment: AspectSentiment
    evidence: str = Field(min_length=1, max_length=300)


class SentimentModelOutput(BaseModel):
    """Strict shape expected from the local Ollama model."""

    model_config = ConfigDict(extra="forbid")

    overall_sentiment: SentimentLabel
    confidence_level: ConfidenceLevel
    aspects: list[SentimentAspect] = Field(max_length=20)
    main_complaint: str = Field(max_length=1000)
    main_appreciation: str = Field(max_length=1000)
    explanation: str = Field(max_length=1000)


class SentimentAnalysisRead(BaseModel):
    feedback_id: str
    submitted_at: datetime
    review_text: str
    overall_sentiment: SentimentLabel
    confidence_level: ConfidenceLevel
    aspects: list[SentimentAspect]
    main_complaint: str | None
    main_appreciation: str | None
    explanation: str
    explanation_source: Literal["model", "evidence_summary"]
    model_name: str
    analyzed_at: datetime


class SentimentAnalyzeBatchRead(BaseModel):
    business_id: UUID
    requested_limit: int
    analyzed_count: int
    cached_count: int
    remaining_count: int
    results: list[SentimentAnalysisRead]


class SentimentDistributionRead(BaseModel):
    sentiment: SentimentLabel
    review_count: int
    percentage: float


class SentimentAspectSummaryRead(BaseModel):
    aspect: str
    mention_count: int
    positive_count: int
    neutral_count: int
    negative_count: int


class SentimentSummaryRead(BaseModel):
    business_id: UUID
    total_reviews: int
    analyzed_reviews: int
    pending_reviews: int
    sentiment_distribution: list[SentimentDistributionRead]
    aspect_summary: list[SentimentAspectSummaryRead]
    recent_analyses: list[SentimentAnalysisRead]
