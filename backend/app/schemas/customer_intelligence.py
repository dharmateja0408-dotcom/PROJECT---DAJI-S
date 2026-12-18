from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class RatingDistributionRead(BaseModel):
    rating: int
    review_count: int
    percentage: Decimal


class DailyFeedbackRead(BaseModel):
    feedback_date: date
    review_count: int
    average_rating: Decimal


class ChannelFeedbackRead(BaseModel):
    channel: str
    review_count: int
    average_rating: Decimal


class RecentFeedbackRead(BaseModel):
    feedback_id: str
    submitted_at: datetime
    rating: int
    review_text: str
    channel: str | None


class CustomerIntelligenceSummaryRead(BaseModel):
    business_id: UUID
    timezone: str
    start_date: date | None
    end_date: date | None
    total_reviews: int
    average_rating: Decimal | None
    rating_distribution: list[RatingDistributionRead]
    daily_feedback: list[DailyFeedbackRead]
    channel_breakdown: list[ChannelFeedbackRead]
    recent_reviews: list[RecentFeedbackRead]
