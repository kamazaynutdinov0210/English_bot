"""FastAPI <-> aiogram webhook bridge with secret verification."""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import APIRouter, Header, HTTPException, Request

from app.security import verify_webhook_secret

router = APIRouter(tags=["telegram-webhook"])


def build_webhook_router(bot: Bot, dp: Dispatcher, *, webhook_secret: str, path: str = "/telegram/webhook") -> APIRouter:
    r = APIRouter()

    @r.post(path)
    async def telegram_webhook(
        request: Request,
        x_telegram_bot_api_secret_token: str | None = Header(default=None),
    ) -> dict:
        if not verify_webhook_secret(x_telegram_bot_api_secret_token, webhook_secret):
            raise HTTPException(status_code=403, detail="bad webhook secret")
        update = Update.model_validate(await request.json())
        await dp.feed_update(bot, update)
        return {"ok": True}

    return r


def make_webhook_router(bot: Bot, dp: Dispatcher, *, webhook_secret: str, path: str) -> APIRouter:
    return build_webhook_router(bot, dp, webhook_secret=webhook_secret, path=path)
