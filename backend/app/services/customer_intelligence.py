from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import CustomerFeedback


ZERO = Decimal("0.00")
AVERAGE_QUANTUM = Decimal("0.01")
PERCENT_QUANTUM = Decimal("0.01")


def _date_filters(
    business_timezone: str,
    start_date: date | None,
    end_date: date | None,
):
    """Convert inclusive business-local dates into UTC boundaries."""
    zone = ZoneInfo(business_timezone)
    filters = []

    if start_date is not None:
        local_start = datetime.combine(
            start_date,
            time.min,
            tzinfo=zone,
        )
        filters.append(
            CustomerFeedback.submitted_at
            >= local_start.astimezone(timezone.utc)
        )

    if end_date is not None:
        exclusive_date = end_date + timedelta(days=1)
        local_end = datetime.combine(
            exclusive_date,
            time.min,
            tzinfo=zone,
        )
        filters.append(
            CustomerFeedback.submitted_at
            < local_end.astimezone(timezone.utc)
        )

    return filters


def _rounded_average(value) -> Decimal | None:
    if value is None:
        return None

    return Decimal(str(value)).quantize(
        AVERAGE_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def get_customer_intelligence_summary(
    db: Session,
    *,
    business_id,
    business_timezone: str,
    start_date: date | None = None,
    end_date: date | None = None,
    recent_limit: int = 10,
) -> dict:
    filters = [
        CustomerFeedback.business_id == business_id,
        *_date_filters(
            business_timezone,
            start_date,
            end_date,
        ),
    ]

    # Overall review count and average rating.
    totals_statement = select(
        func.count(CustomerFeedback.id).label("review_count"),
        func.avg(CustomerFeedback.rating).label("average_rating"),
    ).where(*filters)

    totals = db.execute(totals_statement).one()
    total_reviews = int(totals.review_count or 0)
    average_rating = _rounded_average(totals.average_rating)

    # Always return all five ratings, including ratings with zero reviews.
    rating_statement = (
        select(
            CustomerFeedback.rating,
            func.count(CustomerFeedback.id).label("review_count"),
        )
        .where(*filters)
        .group_by(CustomerFeedback.rating)
        .order_by(CustomerFeedback.rating.asc())
    )

    rating_counts = {
        int(row.rating): int(row.review_count)
        for row in db.execute(rating_statement).all()
    }

    rating_distribution = []

    for rating in range(1, 6):
        count = rating_counts.get(rating, 0)

        percentage = (
            (
                Decimal(count) * Decimal("100")
                / Decimal(total_reviews)
            ).quantize(
                PERCENT_QUANTUM,
                rounding=ROUND_HALF_UP,
            )
            if total_reviews
            else ZERO
        )

        rating_distribution.append(
            {
                "rating": rating,
                "review_count": count,
                "percentage": percentage,
            }
        )

    # Group reviews by the business-local calendar date.
    local_feedback_date = cast(
        func.timezone(
            business_timezone,
            CustomerFeedback.submitted_at,
        ),
        Date,
    ).label("feedback_date")

    daily_statement = (
        select(
            local_feedback_date,
            func.count(CustomerFeedback.id).label("review_count"),
            func.avg(CustomerFeedback.rating).label("average_rating"),
        )
        .where(*filters)
        .group_by(local_feedback_date)
        .order_by(local_feedback_date.asc())
    )

    daily_feedback = [
        {
            "feedback_date": row.feedback_date,
            "review_count": int(row.review_count),
            "average_rating": _rounded_average(row.average_rating),
        }
        for row in db.execute(daily_statement).all()
    ]

    # Treat missing or blank channels as "Unspecified".
    channel_expression = func.coalesce(
        func.nullif(func.trim(CustomerFeedback.channel), ""),
        "Unspecified",
    )

    channel_statement = (
        select(
            channel_expression.label("channel"),
            func.count(CustomerFeedback.id).label("review_count"),
            func.avg(CustomerFeedback.rating).label("average_rating"),
        )
        .where(*filters)
        .group_by(channel_expression)
        .order_by(
            func.count(CustomerFeedback.id).desc(),
            channel_expression.asc(),
        )
    )

    channel_breakdown = [
        {
            "channel": row.channel,
            "review_count": int(row.review_count),
            "average_rating": _rounded_average(row.average_rating),
        }
        for row in db.execute(channel_statement).all()
    ]

    # Recent reviews are returned newest first.
    recent_statement = (
        select(
            CustomerFeedback.feedback_id,
            CustomerFeedback.submitted_at,
            CustomerFeedback.rating,
            CustomerFeedback.review_text,
            CustomerFeedback.channel,
        )
        .where(*filters)
        .order_by(
            CustomerFeedback.submitted_at.desc(),
            CustomerFeedback.feedback_id.asc(),
        )
        .limit(recent_limit)
    )

    recent_reviews = [
        {
            "feedback_id": row.feedback_id,
            "submitted_at": row.submitted_at,
            "rating": int(row.rating),
            "review_text": row.review_text,
            "channel": row.channel,
        }
        for row in db.execute(recent_statement).all()
    ]

    return {
        "business_id": business_id,
        "timezone": business_timezone,
        "start_date": start_date,
        "end_date": end_date,
        "total_reviews": total_reviews,
        "average_rating": average_rating,
        "rating_distribution": rating_distribution,
        "daily_feedback": daily_feedback,
        "channel_breakdown": channel_breakdown,
        "recent_reviews": recent_reviews,
    }
