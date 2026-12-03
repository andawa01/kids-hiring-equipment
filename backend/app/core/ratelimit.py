"""Database-backed rate limiting, so limits hold even with several server processes (SEC-3, SEC-12).
Uses its own short sessions, so recorded failures survive even when the request itself rolls back."""

import math
from datetime import timedelta

from sqlalchemy import delete, func, select

from app.core.database import SessionLocal
from app.core.errors import TooManyRequests
from app.core.timeutil import as_utc, utcnow
from app.models.system import RateEvent


def _recent(bucket: str, window: int):
    since = utcnow() - timedelta(seconds=window)
    with SessionLocal() as s:
        count, oldest = s.execute(
            select(func.count(), func.min(RateEvent.created_at)).where(RateEvent.bucket == bucket, RateEvent.created_at >= since)  # noqa: E501
        ).one()
    return count, as_utc(oldest)


def retry_after(bucket: str, window: int) -> int:
    _, oldest = _recent(bucket, window)
    if oldest is None:
        return 1
    return max(1, math.ceil(window - (utcnow() - oldest).total_seconds()))


def count(bucket: str, window: int) -> int:
    return _recent(bucket, window)[0]


def record(bucket: str) -> None:
    with SessionLocal() as s:
        s.add(RateEvent(bucket=bucket))
        s.commit()


def clear(bucket: str) -> None:
    with SessionLocal() as s:
        s.execute(delete(RateEvent).where(RateEvent.bucket == bucket))
        s.commit()


def enforce(bucket: str, limit: int, window: int) -> None:
    """Count this call; raise 429 if the bucket is already full."""
    n, oldest = _recent(bucket, window)
    if n >= limit:
        wait = max(1, math.ceil(window - (utcnow() - oldest).total_seconds())) if oldest else window
        raise TooManyRequests(wait)
    record(bucket)


def block_if_over(bucket: str, limit: int, window: int) -> None:
    """Raise 429 if there are already `limit` events (does not record)."""
    if count(bucket, window) >= limit:
        raise TooManyRequests(retry_after(bucket, window))


def purge_old(max_age_seconds: int = 86400) -> int:
    with SessionLocal() as s:
        res = s.execute(delete(RateEvent).where(RateEvent.created_at < utcnow() - timedelta(seconds=max_age_seconds)))
        s.commit()
        return res.rowcount or 0  # type: ignore[attr-defined]
