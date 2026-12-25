"""Learning assistant chat. Conversations are not stored on the server."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser
from app.config import get_settings
from app.security import RateLimiter
from app.services import assistant as service

logger = logging.getLogger("app.assistant")
router = APIRouter(prefix="/assistant", tags=["assistant"])
limiter = RateLimiter()


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class Context(BaseModel):
    kind: Literal["grammar", "lesson", "reading", "word", "writing"]
    title: str = Field(default="", max_length=200)
    text: str = Field(default="", max_length=6000)


class ChatIn(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=40)
    context: Context | None = None


@router.get("/capabilities")
async def capabilities(user: CurrentUser) -> dict:
    return {"available": service.is_available()}


@router.post("/chat")
async def chat(payload: ChatIn, user: CurrentUser) -> dict:
    if not service.is_available():
        raise HTTPException(status_code=503, detail="assistant is not configured")
    if payload.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="last message must come from the learner")
    if not limiter.allow(f"assistant:{user.id}", get_settings().assistant_rate_limit_per_hour, 3600):
        raise HTTPException(status_code=429, detail="hourly message limit reached")

    c = payload.context
    messages = service.build_messages(
        [m.model_dump() for m in payload.messages],
        level=user.profile.diagnosed_level if user.profile else None,
        language=user.interface_language,
        context=(c.kind, c.title, c.text) if c else None,
    )
    try:
        return {"reply": await service.complete(messages)}
    except service.AssistantError as exc:
        logger.warning("assistant provider failed: %s", exc)  # never log the conversation
        raise HTTPException(status_code=502, detail="assistant is unavailable, try again") from exc
