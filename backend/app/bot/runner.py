"""Standalone bot process + webhook setup + reminder worker integration."""

from __future__ import annotations

import asyncio
import logging

from app.bot.main import create_bot, create_dispatcher, register_commands, run_polling
from app.config import get_settings
from app.db import get_session_factory

logger = logging.getLogger("bot")


async def amain() -> None:
    settings = get_settings()
    settings.validate_production()  # fail fast on unsafe production config
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required to run the bot")
    bot = create_bot(settings.bot_token)
    dp = create_dispatcher(get_session_factory())

    if settings.bot_mode == "webhook":
        # webhook HTTP route is mounted on the FastAPI app; here we just register with Telegram
        if not settings.webhook_url:
            raise RuntimeError("WEBHOOK_URL required for webhook mode")
        await bot.set_webhook(
            url=settings.webhook_url.rstrip("/") + settings.webhook_path,
            secret_token=settings.webhook_secret or None,
            drop_pending_updates=True,
        )
        await register_commands(bot)
        logger.info("webhook mode: registered %s", settings.webhook_url)
        # keep process alive; updates arrive at the FastAPI app
        while True:  # noqa: ASYNC110  # pragma: no cover
            await asyncio.sleep(3600)
    else:
        await run_polling(bot, dp)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(amain())


if __name__ == "__main__":
    main()

