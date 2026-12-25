"""FastAPI application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import (
    admin,
    assessment,
    assistant,
    auth,
    lessons,
    me,
    media,
    progress,
    reading,
    speaking,
    vocab,
    writing,
)
from app.config import get_settings
from app.db import dispose_engine
from app.security import RateLimiter

logger = logging.getLogger("app")

_rate_limiter = RateLimiter()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_production()
    Path(settings.media_dir).mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240
    # logging without secrets
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    # CORS for the Mini App origin; Mini App uses Bearer token (no cookies) → CSRF-safe
    origins = [o.strip() for o in settings.miniapp_url.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"] if settings.app_env != "production" else origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        # simple per-IP + per-route limit; auth stricter
        ip = request.client.host if request.client else "unknown"
        key = f"{ip}:{request.url.path}"
        limit = settings.auth_rate_limit_per_minute if request.url.path.startswith("/auth") else settings.rate_limit_per_minute
        if not _rate_limiter.allow(key, limit, 60):
            return JSONResponse(status_code=429, content={"detail": "rate limit exceeded"})
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": exc.errors()})

    @app.exception_handler(Exception)
    async def unhandled_exc_handler(request: Request, exc: Exception):
        logger.exception("unhandled error")
        # never leak internals/secrets to client
        return JSONResponse(status_code=500, content={"detail": "internal server error"})

    @app.get("/health", tags=["health"])
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def ready():
        from sqlalchemy import text

        from app.db import get_engine

        try:
            async with get_engine().connect() as conn:
                await conn.execute(text("SELECT 1"))
            return {"status": "ready", "db": "ok"}
        except Exception:  # noqa: BLE001
            return JSONResponse(status_code=503, content={"status": "not ready", "db": "error"})

    for r in (auth.router, me.router, assessment.router, lessons.router, reading.router, writing.router, speaking.router, vocab.router, progress.router, assistant.router, admin.router, media.router):
        app.include_router(r, prefix="/api")

    # serve generated/licensed media
    media_root = Path(settings.media_dir)
    media_root.mkdir(parents=True, exist_ok=True)  # noqa: ASYNC240
    app.mount("/media", StaticFiles(directory=media_root), name="media")

    # seed media bundled with the app (original assets)
    bundled = Path(__file__).resolve().parent / "seed" / "assets"
    if bundled.exists():
        app.mount("/seed-assets", StaticFiles(directory=bundled), name="seed-assets")

    return app


app = create_app()


