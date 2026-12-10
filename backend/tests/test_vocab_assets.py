"""Vocabulary asset completeness (IPA + original illustrations) and profile fields."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import create_app
from app.models import Base
from app.seed.seed import seed_all
from tests.conftest import make_init_data

CONTENT = Path(__file__).resolve().parents[1] / "app" / "seed" / "content" / "vocab.json"
ASSETS = Path(__file__).resolve().parents[1] / "app" / "seed" / "assets"


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await seed_all(session)

    app = create_app()

    async def _override_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    await engine.dispose()


def test_every_seeded_word_has_verified_ipa() -> None:
    data = json.loads(CONTENT.read_text(encoding="utf-8"))
    assert data, "vocab.json must not be empty"
    missing = [v["english"] for v in data if not v.get("ipa") or not v.get("ipa_verified")]
    assert not missing, f"words without verified IPA: {missing}"
    for v in data:
        assert v["ipa"].startswith("/") and v["ipa"].endswith("/"), v["english"]
        assert v["ipa"].count("/") == 2, v["english"]


def test_every_seeded_word_has_an_original_image() -> None:
    data = json.loads(CONTENT.read_text(encoding="utf-8"))
    img_dir = ASSETS / "images"
    missing = []
    for v in data:
        key = " ".join(v["english"].strip().lower().split()).replace(" ", "_")
        f = img_dir / f"word_{key}.svg"
        if not f.exists():
            missing.append(str(f))
    assert not missing, f"missing original illustrations: {missing}"


def test_generated_svgs_are_valid_xml_and_escaped() -> None:
    import xml.etree.ElementTree as ET

    img_dir = ASSETS / "images"
    files = sorted(img_dir.glob("word_*.svg"))
    assert len(files) >= 40
    for f in files:
        root = ET.fromstring(f.read_text(encoding="utf-8"))  # noqa: S314 - raises on malformed XML
        assert root.tag.endswith("svg")
        assert root.get("role") == "img"
        assert root.get("aria-label"), f"missing aria-label in {f.name}"


def test_svg_generator_escapes_markup() -> None:
    from app.seed.generate_media import _xml_escape

    assert "<" not in _xml_escape("<script>")
    assert "&#60;" in _xml_escape("<script>")


async def test_seeded_vocab_rows_carry_ipa_and_image(client) -> None:
    r = await client.post("/api/auth/telegram", json={"init_data": make_init_data(user_id=777001)})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    catalog = await client.get("/api/vocab/catalog?limit=100", headers=headers)
    assert catalog.status_code == 200
    items = catalog.json()
    assert len(items) >= 40
    with_ipa = [i for i in items if i.get("ipa")]
    with_img = [i for i in items if i.get("image_url")]
    assert len(with_ipa) == len(items), "all seeded words should expose IPA"
    assert len(with_img) == len(items), "all seeded words should expose an original image"
    for i in items:
        assert i["ipa"].startswith("/") and i["ipa"].endswith("/")
        assert i["image_url"].startswith("/seed-assets/images/")


async def test_vocab_image_is_served_by_the_app(client) -> None:
    r = await client.post("/api/auth/telegram", json={"init_data": make_init_data(user_id=777002)})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    catalog = (await client.get("/api/vocab/catalog?limit=1", headers=headers)).json()
    url = catalog[0]["image_url"]
    resp = await client.get(url)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("image/svg")
    assert b"<svg" in resp.content


async def test_profile_response_includes_registration_and_status(client) -> None:
    r = await client.post("/api/auth/telegram", json={"init_data": make_init_data(user_id=777003)})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = await client.get("/api/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    for field in ("created_at", "last_active_at", "account_status", "longest_streak", "consent_given"):
        assert field in body, f"missing {field} in profile response"
    assert body["account_status"] == "active"
    assert body["created_at"]


async def test_user_added_word_has_no_ipa_and_no_fake_image(client) -> None:
    r = await client.post("/api/auth/telegram", json={"init_data": make_init_data(user_id=777004)})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    created = await client.post("/api/vocab/cards", headers=headers, json={"english": "quokka", "source": "manual"})
    assert created.status_code == 200
    card = created.json()
    # User-added words must not fabricate an IPA or an illustration.
    assert card.get("ipa") in (None, "")
    assert card.get("image_url") in (None, "")
    assert card.get("emoji") in (None, "")
