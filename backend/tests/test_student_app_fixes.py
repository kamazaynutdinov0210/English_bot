"""Bugs found while rebuilding the Student Mini App, plus its one new read endpoint."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from app.api.routes import lessons as lessons_routes
from app.security import TelegramUser
from app.services.engagement import get_or_create_daily_goal
from app.services.users import get_or_create_user
from tests.test_api_e2e import _auth
from tests.test_engagement import _user


async def test_daily_goal_created_concurrently_is_reused(db_session, monkeypatch) -> None:
    u = await _user(db_session)
    first = await get_or_create_daily_goal(db_session, u, date.today())
    real = db_session.execute
    missed = False

    async def miss_once(stmt, *args, **kwargs):
        # the other request's row appears between our SELECT and our INSERT
        nonlocal missed
        result = await real(stmt, *args, **kwargs)
        if not missed and "FROM daily_goals" in str(stmt):
            missed = True
            return SimpleNamespace(scalar_one_or_none=lambda: None)
        return result

    monkeypatch.setattr(db_session, "execute", miss_once)
    again = await get_or_create_daily_goal(db_session, u, date.today())
    assert again.id == first.id


async def _two_students(client):
    h1, _ = await _auth(client, user_id=1, username="u1")
    h2, _ = await _auth(client, user_id=2, username="u2")
    return h1, h2


async def test_reading_key_reused_by_another_student_is_scored_separately(client) -> None:
    h1, h2 = await _two_students(client)
    material = (await client.get("/api/reading", headers=h1)).json()[0]
    url = f"/api/reading/{material['id']}/submit"
    body = {"answers": {}, "idempotency_key": "reading-1-0"}
    first = (await client.post(url, headers=h1, json=body)).json()
    other = (await client.post(url, headers=h2, json=body)).json()
    assert "idempotent_replay" not in other and other["results"]
    replay = (await client.post(url, headers=h1, json=body)).json()
    assert replay["idempotent_replay"] is True
    assert replay["results"] == first["results"] and replay["percent"] == first["percent"]
    assert len((await client.get("/api/reading/history/me", headers=h2)).json()) == 1


async def test_quiz_key_reused_by_another_student_is_scored_separately(client) -> None:
    h1, h2 = await _two_students(client)
    course = (await client.get("/api/courses", headers=h1)).json()[0]
    lesson = (await client.get(f"/api/courses/{course['id']}/lessons", headers=h1)).json()[0]
    url = f"/api/lessons/{lesson['id']}/quiz"
    body = {"answers": {}, "idempotency_key": "quiz-1-0"}
    await client.post(url, headers=h1, json=body)
    other = await client.post(url, headers=h2, json=body)
    assert other.status_code == 200, other.text
    assert "idempotent_replay" not in other.json()
    assert (await client.post(url, headers=h1, json=body)).json()["idempotent_replay"] is True


async def test_review_key_reused_by_another_student_counts(client) -> None:
    h1, h2 = await _two_students(client)
    item = (await client.get("/api/vocab/catalog", headers=h1)).json()[0]
    for h in (h1, h2):
        card = (await client.post("/api/vocab/cards", headers=h, json={"english": item["english"]})).json()
        card_id = card.get("card_id", card.get("id"))
        r = await client.post(f"/api/vocab/cards/{card_id}/review", headers=h, json={"grade": "good", "idempotency_key": "same"})
        assert "idempotent_replay" not in r.json(), r.text
        assert (await client.get("/api/progress/today", headers=h)).json()["reviews_done"] == 1


async def test_xp_history_is_per_day_and_private(client) -> None:
    h1, h2 = await _two_students(client)
    material = (await client.get("/api/reading", headers=h1)).json()[0]
    await client.post(f"/api/reading/{material['id']}/submit", headers=h1, json={"answers": {}})
    today = (await client.get("/api/progress/today", headers=h1)).json()
    rows = (await client.get("/api/progress/xp-history?days=7", headers=h1)).json()
    assert rows == [{"local_date": today["local_date"], "xp": today["total_xp"]}]
    assert (await client.get("/api/progress/xp-history", headers=h2)).json() == []
    assert (await client.get("/api/progress/xp-history?days=0", headers=h1)).status_code == 422


async def test_first_sign_in_racing_another_reuses_the_account(db_session, monkeypatch) -> None:
    tg = TelegramUser(id=555, first_name="New")
    first = await get_or_create_user(db_session, tg, "en")
    await db_session.commit()
    real = db_session.execute
    missed = False

    async def miss_once(stmt, *args, **kwargs):
        nonlocal missed
        result = await real(stmt, *args, **kwargs)
        if not missed and "FROM users" in str(stmt):
            missed = True
            return SimpleNamespace(scalar_one_or_none=lambda: None)
        return result

    monkeypatch.setattr(db_session, "execute", miss_once)
    again = await get_or_create_user(db_session, tg, "en")
    assert again.id == first.id and again.settings is not None and again.profile is not None


async def test_browser_recording_type_with_codec_parameter_is_accepted(client) -> None:
    headers, _ = await _auth(client)
    sid = (await client.post("/api/speaking/sessions", headers=headers, json={"context_type": "free"})).json()["session_id"]
    url = f"/api/speaking/sessions/{sid}/attempts"
    r = await client.post(url, headers=headers, files={"audio": ("voice.webm", b"x", "audio/webm;codecs=opus")})
    assert r.status_code == 200, r.text
    r = await client.post(url, headers=headers, files={"audio": ("x.exe", b"x", "application/octet-stream")})
    assert r.status_code == 415


async def test_concurrent_lesson_start_does_not_fail(client, monkeypatch) -> None:
    headers, _ = await _auth(client)
    course = (await client.get("/api/courses", headers=headers)).json()[0]
    lesson = (await client.get(f"/api/courses/{course['id']}/lessons", headers=headers)).json()[0]
    url = f"/api/lessons/{lesson['id']}/start"
    assert (await client.post(url, headers=headers)).status_code == 200

    async def not_there_yet(*args):
        return None

    monkeypatch.setattr(lessons_routes, "_lesson_progress", not_there_yet)
    assert (await client.post(url, headers=headers)).status_code == 200
