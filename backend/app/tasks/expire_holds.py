"""Run every few minutes (cron or scheduler): python -m app.tasks.expire_holds"""
from app.core.db import SessionLocal
from app.services.bookings import expire_holds, purge_expired_idempotency_keys

if __name__ == "__main__":
    with SessionLocal() as db:
        expired = expire_holds(db)
        purged = purge_expired_idempotency_keys(db)
        print(f"Expired {expired} pending bookings; purged {purged} idempotency keys.")
