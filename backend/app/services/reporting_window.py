from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo


def completed_day_window(timezone_name: str, days: int, now: datetime | None = None):
    """UTC bounds for the last N completed business-calendar days."""
    zone = ZoneInfo(timezone_name)
    today = (now or datetime.now(UTC)).astimezone(zone).date()
    return (
        datetime.combine(today - timedelta(days=days), time.min, zone).astimezone(UTC),
        datetime.combine(today, time.min, zone).astimezone(UTC),
    )
