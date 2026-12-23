"""PostgreSQL serialized sliding windows shared by all API workers."""
import hashlib
import uuid
from datetime import timedelta

from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine


def _key(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def consume_limits(ip: str, auth: bool, api_limit: int) -> str | None:
    buckets = [("api", _key("api:" + ip), api_limit)]
    if auth:
        buckets.append(("auth", _key("auth:" + ip), 15))

    with engine.begin() as db:
        # Acquire every applicable lock before checking or recording events.
        # Sorted order keeps lock acquisition deterministic.
        for key in sorted(bucket[1] for bucket in buckets):
            lock = int.from_bytes(bytes.fromhex(key)[:8], "big", signed=True)
            db.execute(
                text("SELECT pg_advisory_xact_lock(:key)"),
                {"key": lock},
            )

        now = db.execute(text("SELECT clock_timestamp()")).scalar_one()
        cutoff = now - timedelta(seconds=60)

        # Check all limits first. A rejected request must consume no quota.
        for name, key, limit in buckets:
            count = db.execute(
                text(
                    "SELECT count(*) FROM rate_limit_events "
                    "WHERE bucket = :bucket AND created_at > :cutoff"
                ),
                {"bucket": key, "cutoff": cutoff},
            ).scalar_one()

            if count >= limit:
                return name

        # Record only after every applicable bucket has passed.
        for _, key, _ in buckets:
            db.execute(
                text(
                    "INSERT INTO rate_limit_events (id, bucket, created_at) "
                    "VALUES (:id, :bucket, :now)"
                ),
                {"id": uuid.uuid4(), "bucket": key, "now": now},
            )

        if uuid.uuid4().int % 100 == 0:
            db.execute(
                text("DELETE FROM rate_limit_events WHERE created_at < :cutoff"),
                {"cutoff": cutoff},
            )

    return None


def reset_test_limits():
    if engine.url.database != "dajis_v2_test":
        raise RuntimeError("Rate-limit reset requires dajis_v2_test.")
    with engine.begin() as db:
        if db.execute(text("SELECT current_database()")).scalar_one() != "dajis_v2_test":
            raise RuntimeError("Rate-limit reset requires dajis_v2_test.")
        db.execute(text("DELETE FROM rate_limit_events"))
