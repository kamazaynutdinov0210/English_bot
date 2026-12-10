from __future__ import annotations

import hashlib
import hmac
import json
import os
import urllib.parse

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN")
os.environ.setdefault("SECRET_KEY", "test-secret-key-test-secret-key-32b")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("MINIAPP_URL", "http://localhost:5173")

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

TEST_BOT_TOKEN = os.environ["BOT_TOKEN"]


def make_init_data(
    *,
    user_id: int = 424242,
    first_name: str = "Test",
    username: str = "tester",
    auth_date: int | None = None,
    bot_token: str = TEST_BOT_TOKEN,
    extra: dict[str, str] | None = None,
    tamper: bool = False,
) -> str:
    """Build a properly signed Telegram initData string for tests."""
    import time

    fields: dict[str, str] = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAE1",
        "user": json.dumps({"id": user_id, "first_name": first_name, "username": username, "language_code": "en"}, separators=(",", ":")),
    }
    if extra:
        fields.update(extra)
    data_check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    sig = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    fields["hash"] = ("0" * 64) if tamper else sig
    return urllib.parse.urlencode(fields)


@pytest.fixture
def init_data() -> str:
    return make_init_data()


# ---------------- async DB fixture ----------------
import sqlalchemy.ext.asyncio  # noqa: E402

from app.db import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.seed.seed import seed_all  # noqa: E402


@pytest.fixture
async def db_session():
    from sqlalchemy.pool import StaticPool

    engine = sqlalchemy.ext.asyncio.create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = sqlalchemy.ext.asyncio.async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await seed_all(session)

    app = create_app()

    # make service-layer DB access use the same in-memory test engine
    from app import db as app_db

    app_db._engine = engine
    app_db._session_factory = factory

    async def _override_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db

    # expose factory for admin setup
    app.state.test_factory = factory

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        ac.app = app  # type: ignore[attr-defined]
        yield ac
    await engine.dispose()
