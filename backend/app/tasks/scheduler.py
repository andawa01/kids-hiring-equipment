"""Background jobs (OPS-8). Run either inside the API (RUN_SCHEDULER=true) or as its own process/container:
    python -m app.tasks.scheduler
Every job is safe to run from several processes at once (rows are locked with SKIP LOCKED)."""

import asyncio
import logging
import time

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.logging import setup_logging
from app.services import maintenance

log = logging.getLogger("partyplay.tasks")
_last_daily = 0.0


def sweep_once() -> dict:
    with SessionLocal() as db:
        return maintenance.run_minute_jobs(db)


def daily_once() -> dict:
    with SessionLocal() as db:
        return maintenance.run_daily_jobs(db)


async def run_forever() -> None:
    global _last_daily
    _last_daily = time.time() - 86400 + 300  # first daily run ~5 minutes after start
    while True:
        try:
            done = await asyncio.to_thread(sweep_once)
            if any(done.values()):
                log.info("jobs: %s", done)
            if time.time() - _last_daily >= 86400:
                _last_daily = time.time()
                log.info("daily jobs: %s", await asyncio.to_thread(daily_once))
        except Exception:
            log.exception("scheduled job failed")
        await asyncio.sleep(settings.sweep_interval_seconds)


if __name__ == "__main__":
    setup_logging(settings.log_level, settings.log_json)
    asyncio.run(run_forever())
