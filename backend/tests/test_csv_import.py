"""CSV vocabulary import/export (safe, transactional)."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import create_app
from app.models import AdminRole, Base, User
from tests.conftest import make_init_data

CSV_OK = "english,part_of_speech,definition_en,cefr_level,translations_json\napple,noun,a fruit,A1,{\"ru\":\"яблоко\"}\nriver,noun,a stream of water,A1,{}\n"
CSV_BAD_DUP = "english\napple\napple\n"
CSV_BAD_JSON = "english,translations_json\napple,{not json}\n"
CSV_NO_HEADER = "word\napple\n"


@pytest.fixture
async def admin_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    app = create_app()
    async def _db():
        async with factory() as s:
            yield s
    app.dependency_overrides[get_db] = _db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as ac:
        # auth + promote admin
        r = await ac.post("/api/auth/telegram", json={"init_data": make_init_data(user_id=42)})
        tok = r.json()["access_token"]
        async with factory() as s:
            u = (await s.execute(__import__("sqlalchemy").select(User).where(User.telegram_id == 42))).scalar_one()
            u.admin_role = AdminRole.CONTENT_MANAGER
            await s.commit()
        ac.headers["Authorization"] = f"Bearer {tok}"
        yield ac
    await engine.dispose()


async def test_csv_import_ok_and_export(admin_client) -> None:
    r = await admin_client.post("/api/admin/import/vocabulary.csv", files={"file": ("v.csv", CSV_OK, "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["added"] == 2
    # export CSV
    r = await admin_client.get("/api/admin/export/vocabulary.csv")
    assert r.status_code == 200
    body = r.text
    assert "apple" in body and "river" in body
    assert r.headers["content-type"].startswith("text/csv")


async def test_csv_import_rejects_duplicates(admin_client) -> None:
    r = await admin_client.post("/api/admin/import/vocabulary.csv", files={"file": ("v.csv", CSV_BAD_DUP, "text/csv")})
    assert r.status_code == 422


async def test_csv_import_rejects_bad_json_cell(admin_client) -> None:
    r = await admin_client.post("/api/admin/import/vocabulary.csv", files={"file": ("v.csv", CSV_BAD_JSON, "text/csv")})
    assert r.status_code == 422


async def test_csv_import_requires_english_header(admin_client) -> None:
    r = await admin_client.post("/api/admin/import/vocabulary.csv", files={"file": ("v.csv", CSV_NO_HEADER, "text/csv")})
    assert r.status_code == 422


async def test_csv_import_transactional(admin_client) -> None:
    # one bad row → nothing added
    csv = "english,translations_json\napple,{}\nriver,{bad}\n"
    r = await admin_client.post("/api/admin/import/vocabulary.csv", files={"file": ("v.csv", csv, "text/csv")})
    assert r.status_code == 422
    r = await admin_client.get("/api/admin/export/vocabulary")
    assert all(v["english"] != "apple" for v in r.json())
