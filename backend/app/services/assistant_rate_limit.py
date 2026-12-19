from datetime import datetime, timedelta, timezone
from math import ceil
import uuid

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import AssistantRateLimit


class AssistantRateLimitExceeded(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = max(1, retry_after)
        super().__init__("DAJIS AI request limit reached.")


def consume_assistant_request(db: Session, user_id: uuid.UUID) -> None:
    """Consume one AI request quota for a user, atomically across workers."""
    now = datetime.now(timezone.utc)
    minute_start = now.replace(second=0, microsecond=0)
    hour_start = now.replace(minute=0, second=0, microsecond=0)

    statement = pg_insert(AssistantRateLimit).values(
        user_id=user_id,
        minute_window_start=minute_start,
        minute_count=1,
        hour_window_start=hour_start,
        hour_count=1,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[AssistantRateLimit.user_id],
        set_={
            "minute_window_start": minute_start,
            "minute_count": case(
                (
                    AssistantRateLimit.minute_window_start == minute_start,
                    AssistantRateLimit.minute_count + 1,
                ),
                else_=1,
            ),
            "hour_window_start": hour_start,
            "hour_count": case(
                (
                    AssistantRateLimit.hour_window_start == hour_start,
                    AssistantRateLimit.hour_count + 1,
                ),
                else_=1,
            ),
        },
    ).returning(
        AssistantRateLimit.minute_count,
        AssistantRateLimit.hour_count,
    )

    counts = db.execute(statement).one()
    # Persist the quota even when the request is rejected, before any costly
    # analytics or Ollama work begins.
    db.commit()

    retry_windows: list[float] = []
    if counts.minute_count > settings.ASSISTANT_RATE_LIMIT_PER_MINUTE:
        retry_windows.append(
            (minute_start + timedelta(minutes=1) - now).total_seconds()
        )
    if counts.hour_count > settings.ASSISTANT_RATE_LIMIT_PER_HOUR:
        retry_windows.append(
            (hour_start + timedelta(hours=1) - now).total_seconds()
        )

    if retry_windows:
        # Both limits must have reset, so return the longest active wait.
        raise AssistantRateLimitExceeded(ceil(max(retry_windows)))
