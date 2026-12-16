"""Background worker / scheduler.

Runs due notification jobs in a loop. Idempotent; safe to run one instance.
(Documented: run exactly one scheduler in MVP; DB unique keys + status
transitions + stale recovery make accidental double-run safe.)

    python -m app.worker.main
"""

from __future__ import annotations

import asyncio
import logging

from app.config import get_settings
from app.db import get_session_factory
from app.services.notifications import TelegramHttpSender, run_due_jobs

logger = logging.getLogger("worker")


async def run_once() -> dict:
    settings = get_settings()
    sender = TelegramHttpSender(settings.bot_token, settings.telegram_api_base)
    factory = get_session_factory()
    async with factory() as session:
        stats = await run_due_jobs(session, sender)
        await session.commit()
        return stats


async def amain() -> None:
    settings = get_settings()
    settings.validate_production()  # fail fast on unsafe production config
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required for the notification worker")
    logger.info("scheduler started; interval=%ss", settings.scheduler_interval_seconds)
    while True:
        try:
            stats = await run_once()
            if stats.get("picked"):
                logger.info("scheduler tick %s", stats)
        except Exception:  # noqa: BLE001
            logger.exception("scheduler tick failed")
        await asyncio.sleep(settings.scheduler_interval_seconds)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(amain())


if __name__ == "__main__":
    main()
