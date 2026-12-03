"""Housekeeping jobs and integrity checks (OPS-8, BOOK-13, DB-9)."""

import logging
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.timeutil import today_local, utcnow
from app.models.catalog import Equipment
from app.models.system import IdempotencyKey, RevokedToken
from app.services import availability, bookings, payments

log = logging.getLogger("partyplay.maintenance")


def find_overbookings(db: Session) -> list[dict]:
    """The core invariant, verified straight from the data: units held on any day never exceed units owned."""
    problems = []
    for eq in db.execute(select(Equipment)).scalars().unique().all():
        peak, day = availability.peak_held(db, eq.id, today_local())
        if peak > eq.total_units:
            problems.append(
                {
                    "equipment_id": eq.id,
                    "name": eq.name,
                    "owned": eq.total_units,
                    "peak_held": peak,
                    "first_day": day.isoformat() if day else None,
                }
            )
    return problems


def purge_expired(db: Session) -> dict:
    now = utcnow()
    tokens = db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now)).rowcount or 0  # type: ignore[attr-defined]
    keys = db.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < now - timedelta(hours=48))).rowcount or 0  # type: ignore[attr-defined]
    db.commit()
    return {"revoked_tokens": tokens, "idempotency_keys": keys, "rate_events": ratelimit.purge_old()}


def run_minute_jobs(db: Session) -> dict:
    return {
        "holds_expired": bookings.expire_stale_holds(db),
        "bookings_completed": bookings.complete_finished_bookings(db),
        "stk_expired": payments.expire_stale_stk(db),
    }


def run_daily_jobs(db: Session) -> dict:
    problems = find_overbookings(db)
    if problems:
        log.error("INTEGRITY: overbooked equipment found: %s", problems)
    result = {"anonymised_customers": bookings.anonymise_old_customers(db), "overbookings": len(problems)}
    result.update(purge_expired(db))
    return result
