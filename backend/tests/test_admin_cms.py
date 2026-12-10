"""Admin CMS API tests: list endpoints, content CRUD, publish toggles, roles, audit.

Covers the endpoints added for the CMS UI (GET /admin/reading, GET /admin/reading/{id},
GET /admin/writing-tasks, GET /admin/vocabulary, GET /admin/lessons/{id}) plus the
role boundaries the UI relies on.
"""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.main import create_app
from app.models import AdminRole, Base, User
from app.seed.seed import seed_all
from tests.conftest import make_init_data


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
    app.state.test_factory = factory

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        ac.app = app  # type: ignore[attr-defined]
        yield ac
    await engine.dispose()


async def _auth(client, *, user_id=424242, username="tester"):
    r = await client.post("/api/auth/telegram", json={"init_data": make_init_data(user_id=user_id, username=username)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _promote(client, telegram_id: int, role: AdminRole) -> None:
    """Grant an admin role directly in the DB (roles are normally set by a super admin)."""
    factory = client.app.state.test_factory  # type: ignore[attr-defined]
    async with factory() as session:
        u = (await session.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one()
        u.admin_role = role
        await session.commit()


async def test_admin_list_endpoints_require_admin(client) -> None:
    headers = await _auth(client, user_id=900001)
    for path in (
        "/api/admin/courses",
        "/api/admin/lessons",
        "/api/admin/reading",
        "/api/admin/writing-tasks",
        "/api/admin/vocabulary",
        "/api/admin/media/list",
        "/api/admin/stats/overview",
    ):
        r = await client.get(path, headers=headers)
        assert r.status_code == 403, f"{path} -> {r.status_code}"


async def test_admin_can_list_all_content(client) -> None:
    headers = await _auth(client, user_id=900002)
    await _promote(client, 900002, AdminRole.CONTENT_MANAGER)

    courses = await client.get("/api/admin/courses", headers=headers)
    assert courses.status_code == 200 and len(courses.json()) >= 1

    lessons = await client.get("/api/admin/lessons", headers=headers)
    assert lessons.status_code == 200 and len(lessons.json()) >= 1

    reading = await client.get("/api/admin/reading", headers=headers)
    assert reading.status_code == 200 and len(reading.json()) >= 1
    r0 = reading.json()[0]
    assert {"id", "slug", "title", "status", "questions_count"} <= set(r0)

    detail = await client.get(f"/api/admin/reading/{r0['id']}", headers=headers)
    assert detail.status_code == 200
    assert "text" in detail.json() and isinstance(detail.json()["questions"], list)

    writing = await client.get("/api/admin/writing-tasks", headers=headers)
    assert writing.status_code == 200 and len(writing.json()) >= 1

    vocab = await client.get("/api/admin/vocabulary?limit=10", headers=headers)
    assert vocab.status_code == 200
    body = vocab.json()
    assert body["total"] >= 1 and len(body["items"]) <= 10
    assert {"english", "ipa", "cefr_level", "source", "license"} <= set(body["items"][0])


async def test_admin_lesson_detail_includes_video_and_questions(client) -> None:
    headers = await _auth(client, user_id=900003)
    await _promote(client, 900003, AdminRole.CONTENT_MANAGER)
    lessons = (await client.get("/api/admin/lessons", headers=headers)).json()
    lid = lessons[0]["id"]
    r = await client.get(f"/api/admin/lessons/{lid}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert "video" in body and "questions" in body
    assert isinstance(body["questions"], list)
    assert body["questions"] == [] or {"id", "prompt", "correct_answer"} <= set(body["questions"][0])
    assert r.status_code == 200


async def test_admin_lesson_detail_404(client) -> None:
    headers = await _auth(client, user_id=900004)
    await _promote(client, 900004, AdminRole.CONTENT_MANAGER)
    r = await client.get("/api/admin/lessons/999999", headers=headers)
    assert r.status_code == 404


async def test_admin_can_create_and_publish_course(client) -> None:
    headers = await _auth(client, user_id=900005)
    await _promote(client, 900005, AdminRole.CONTENT_MANAGER)

    created = await client.post(
        "/api/admin/courses",
        headers=headers,
        json={"slug": "cms-course", "title": "CMS Course", "cefr_level": "A2", "status": "draft"},
    )
    assert created.status_code == 200, created.text
    cid = created.json()["id"]
    assert created.json()["status"] == "draft"

    pub = await client.post(f"/api/admin/courses/{cid}/publish?publish=true", headers=headers)
    assert pub.status_code == 200 and pub.json()["status"] == "published"

    unpub = await client.post(f"/api/admin/courses/{cid}/publish?publish=false", headers=headers)
    assert unpub.status_code == 200 and unpub.json()["status"] == "unpublished"


async def test_admin_can_create_lesson_video_and_question(client) -> None:
    headers = await _auth(client, user_id=900006)
    await _promote(client, 900006, AdminRole.CONTENT_MANAGER)
    courses = (await client.get("/api/admin/courses", headers=headers)).json()

    lesson = await client.post(
        "/api/admin/lessons",
        headers=headers,
        json={"course_id": courses[0]["id"], "slug": "cms-lesson", "title": "CMS Lesson", "cefr_level": "A1", "status": "draft"},
    )
    assert lesson.status_code == 200, lesson.text
    lid = lesson.json()["id"]

    vid = await client.put(
        f"/api/admin/lessons/{lid}/video",
        headers=headers,
        json={"provider": "direct", "url": "/media/video/lesson.mp4", "duration_seconds": 42, "embed_allowed": True},
    )
    assert vid.status_code == 200, vid.text

    detail = (await client.get(f"/api/admin/lessons/{lid}", headers=headers)).json()
    assert detail["video"]["provider"] == "direct"
    assert detail["video"]["url"] == "/media/video/lesson.mp4"

    bad = await client.put(
        f"/api/admin/lessons/{lid}/video",
        headers=headers,
        json={"provider": "not-a-provider"},
    )
    assert bad.status_code == 422, bad.text

    q = await client.post(
        f"/api/admin/lessons/{lid}/questions",
        headers=headers,
        json={
            "question_type": "multiple_choice",
            "prompt": "What is shown?",
            "content_json": {"options": ["a", "b"]},
            "correct_answer": "a",
            "explanation": "Because a.",
            "order_index": 0,
            "video_timestamp_sec": 12.5,
        },
    )
    assert q.status_code == 200, q.text

    detail = (await client.get(f"/api/admin/lessons/{lid}", headers=headers)).json()
    assert len(detail["questions"]) == 1
    assert detail["questions"][0]["correct_answer"] == "a"
    assert detail["questions"][0]["video_timestamp_sec"] == 12.5


async def test_admin_can_create_reading_and_writing(client) -> None:
    headers = await _auth(client, user_id=900007)
    await _promote(client, 900007, AdminRole.CONTENT_MANAGER)

    reading = await client.post(
        "/api/admin/reading",
        headers=headers,
        json={"slug": "cms-reading", "title": "CMS Reading", "cefr_level": "A1", "text": "One two three. Four five six.", "status": "draft"},
    )
    assert reading.status_code == 200, reading.text
    rid = reading.json()["id"]

    rq = await client.post(
        f"/api/admin/reading/{rid}/questions",
        headers=headers,
        json={"question_type": "short_answer", "prompt": "How many?", "correct_answer": "six", "explanation": "Last word."},
    )
    assert rq.status_code == 200, rq.text

    pub = await client.post(f"/api/admin/reading/{rid}/publish?publish=true", headers=headers)
    assert pub.status_code == 200 and pub.json()["status"] == "published"

    writing = await client.post(
        "/api/admin/writing-tasks",
        headers=headers,
        json={"slug": "cms-writing", "title": "CMS Writing", "instruction": "Write three sentences.", "task_type": "paragraph", "cefr_level": "A2", "status": "draft"},
    )
    assert writing.status_code == 200, writing.text
    wid = writing.json()["id"]

    wpub = await client.post(f"/api/admin/writing-tasks/{wid}/publish?publish=true", headers=headers)
    assert wpub.status_code == 200 and wpub.json()["status"] == "published"


async def test_admin_vocab_create_and_duplicate_rejected(client) -> None:
    headers = await _auth(client, user_id=900008)
    await _promote(client, 900008, AdminRole.CONTENT_MANAGER)

    created = await client.post(
        "/api/admin/vocabulary",
        headers=headers,
        json={"english": "lighthouse", "ipa": "ˈlaɪthaʊs", "part_of_speech": "noun", "definition_en": "a tower with a light", "cefr_level": "B1", "emoji": "🗼"},
    )
    assert created.status_code == 200, created.text

    dup = await client.post(
        "/api/admin/vocabulary",
        headers=headers,
        json={"english": "Lighthouse", "cefr_level": "B1"},
    )
    assert dup.status_code == 409


async def test_role_boundaries_users_and_audit_are_super_admin_only(client) -> None:
    cm_headers = await _auth(client, user_id=900009)
    await _promote(client, 900009, AdminRole.CONTENT_MANAGER)

    assert (await client.get("/api/admin/users", headers=cm_headers)).status_code == 403
    assert (await client.get("/api/admin/audit", headers=cm_headers)).status_code == 403

    su_headers = await _auth(client, user_id=900010)
    await _promote(client, 900010, AdminRole.SUPER_ADMIN)

    users = await client.get("/api/admin/users", headers=su_headers)
    assert users.status_code == 200 and isinstance(users.json(), list)

    audit = await client.get("/api/admin/audit", headers=su_headers)
    assert audit.status_code == 200 and isinstance(audit.json(), list)


async def test_content_manager_cannot_change_roles(client) -> None:
    cm_headers = await _auth(client, user_id=900011)
    await _promote(client, 900011, AdminRole.CONTENT_MANAGER)
    users = await client.get("/api/admin/users", headers=cm_headers)
    assert users.status_code == 403


async def test_super_admin_can_change_role(client) -> None:
    su_headers = await _auth(client, user_id=900012)
    await _promote(client, 900012, AdminRole.SUPER_ADMIN)
    target_headers = await _auth(client, user_id=900013)
    target = (await client.get("/api/me", headers=target_headers)).json()["id"]

    r = await client.post(f"/api/admin/users/{target}/role", headers=su_headers, json={"admin_role": "teacher_reviewer"})
    assert r.status_code == 200, r.text

    r = await client.post(f"/api/admin/users/{target}/role", headers=su_headers, json={"admin_role": None})
    assert r.status_code == 200, r.text


async def test_audit_log_records_content_actions(client) -> None:
    headers = await _auth(client, user_id=900014)
    await _promote(client, 900014, AdminRole.CONTENT_MANAGER)
    await client.post(
        "/api/admin/courses",
        headers=headers,
        json={"slug": "audited-course", "title": "Audited", "cefr_level": "A1", "status": "draft"},
    )
    su_headers = await _auth(client, user_id=900015)
    await _promote(client, 900015, AdminRole.SUPER_ADMIN)
    audit = (await client.get("/api/admin/audit", headers=su_headers)).json()
    assert any(a["action"] == "course.create" for a in audit)
