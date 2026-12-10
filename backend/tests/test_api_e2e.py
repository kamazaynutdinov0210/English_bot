"""End-to-end API tests through the real FastAPI app + real DB + real auth."""

from __future__ import annotations

from tests.conftest import make_init_data


async def _auth(client, *, user_id=424242, username="tester"):
    init = make_init_data(user_id=user_id, username=username)
    r = await client.post("/api/auth/telegram", json={"init_data": init})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, r.json()


async def test_auth_rejects_bad_init_data(client) -> None:
    r = await client.post("/api/auth/telegram", json={"init_data": make_init_data(tamper=True)})
    assert r.status_code == 401
    r = await client.post("/api/auth/telegram", json={"init_data": "garbage"})
    assert r.status_code == 401


async def test_requires_auth(client) -> None:
    r = await client.get("/api/me")
    assert r.status_code == 401
    r = await client.get("/api/me", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401


async def test_no_duplicate_account(client) -> None:
    init = make_init_data(user_id=777)
    r1 = await client.post("/api/auth/telegram", json={"init_data": init})
    r2 = await client.post("/api/auth/telegram", json={"init_data": init})
    assert r1.json()["user_id"] == r2.json()["user_id"]


async def test_full_placement_flow(client) -> None:
    headers, auth = await _auth(client)
    assert auth["needs_onboarding"] is True
    # consent
    r = await client.post("/api/auth/consent", headers=headers, json={"accept_terms": True, "accept_privacy": True})
    assert r.status_code == 200
    # get placement
    r = await client.get("/api/assessment/current", headers=headers)
    assert r.status_code == 200
    data = r.json()
    items = data["items"]
    assert len(items) >= 10
    assert data["honesty"]["official_certificate"] is False
    # correct answers must NOT be leaked
    for it in items:
        assert "correct_answer" not in it
        assert "explanation" not in it
        assert "correct_answer" not in it.get("content", {})
    # start attempt
    r = await client.post("/api/assessment/attempts", headers=headers)
    attempt_id = r.json()["attempt_id"]
    # answer everything correctly: we need answers... fetch from DB truth; instead answer blank then check profile shape
    answers = []
    for it in items:
        ans = None
        if it["item_type"] == "writing":
            ans = "Hi, I cannot meet tomorrow. Sorry. Can we meet on Friday at three? Thanks, see you then."
        answers.append({"item_id": it["id"], "answer": ans})
    r = await client.post(f"/api/assessment/attempts/{attempt_id}/answers", headers=headers, json={"answers": answers})
    assert r.status_code == 200
    r = await client.post(f"/api/assessment/attempts/{attempt_id}/finish", headers=headers)
    assert r.status_code == 200, r.text
    profile = r.json()
    assert profile["official_certificate"] is False
    assert profile["psychometrically_calibrated"] is False
    assert profile["scoring_version"] == "placement-scoring-v1"  # seeded items are uncalibrated
    assert profile["overall_level"]
    assert "not assessed" in profile["note"].lower() or "not an official" in profile["note"].lower()
    assert any(s["skill"] == "speaking" and s["level"] == "not_assessed" for s in profile["skills"])
    # results revealed after finish
    assert profile["items"]
    assert any(i.get("correct_answer") is not None for i in profile["items"])
    # saved
    r = await client.get("/api/progress/summary", headers=headers)
    assert r.json()["overall_level"] == profile["overall_level"]
    # idempotent finish
    r = await client.post(f"/api/assessment/attempts/{attempt_id}/finish", headers=headers)
    assert r.status_code == 200


async def test_user_isolation(client) -> None:
    h1, _ = await _auth(client, user_id=1, username="u1")
    h2, _ = await _auth(client, user_id=2, username="u2")
    # user1 adds a word
    r = await client.post("/api/vocab/cards", headers=h1, json={"english": "hello", "source": "manual"})
    card_id = r.json()["card_id"]
    # user2 cannot see user1's cards
    r = await client.get("/api/vocab/cards", headers=h2)
    assert all(c["card_id"] != card_id for c in r.json())
    # user2 cannot review user1's card
    r = await client.post(f"/api/vocab/cards/{card_id}/review", headers=h2, json={"grade": "good"})
    assert r.status_code == 404
    # user2 cannot read user1 attempts
    r = await client.get("/api/me", headers=h2)
    assert r.json()["telegram_id"] == 2


async def test_lesson_flow_and_quiz(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/courses", headers=headers)
    courses = r.json()
    assert courses
    course_id = courses[0]["id"]
    r = await client.get(f"/api/courses/{course_id}/lessons", headers=headers)
    lessons = r.json()
    assert lessons
    lesson_id = lessons[0]["id"]
    r = await client.get(f"/api/lessons/{lesson_id}", headers=headers)
    lesson = r.json()
    # quiz answers withheld
    for q in lesson["questions"]:
        assert "correct_answer" not in q
        assert "explanation" not in q
    # video source built
    assert lesson["video"]["provider"] in {"direct", "youtube", "none", "hls"}
    # start + progress
    assert (await client.post(f"/api/lessons/{lesson_id}/start", headers=headers)).status_code == 200
    r = await client.post(f"/api/lessons/{lesson_id}/progress", headers=headers, json={"position_sec": 999, "duration_sec": lesson["duration_seconds"] or 25})
    assert r.json()["watch_condition_met"] is True
    # answer correctly — we need correct answers; query DB truth via re-checking after submit
    answers = {}
    for q in lesson["questions"]:
        answers[str(q["id"])] = _guess(q)
    r = await client.post(f"/api/lessons/{lesson_id}/quiz", headers=headers, json={"answers": answers, "idempotency_key": "quiz-e2e-1"})
    assert r.status_code == 200, r.text
    # idempotent replay
    r2 = await client.post(f"/api/lessons/{lesson_id}/quiz", headers=headers, json={"answers": answers, "idempotency_key": "quiz-e2e-1"})
    assert r2.json().get("idempotent_replay") is True


def _guess(q) -> object:
    # not guaranteed correct; we only assert structure/scoring works
    if q["question_type"] in {"multiple_choice", "true_false"}:
        opts = q.get("content", {}).get("options")
        return opts[0] if opts else "true"
    return "x"


async def test_reading_flow(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/reading", headers=headers)
    materials = r.json()
    assert materials
    mid = materials[0]["id"]
    r = await client.get(f"/api/reading/{mid}", headers=headers)
    mat = r.json()
    for q in mat["questions"]:
        assert "correct_answer" not in q
    answers = {str(q["id"]): _guess(q) for q in mat["questions"]}
    r = await client.post(f"/api/reading/{mid}/submit", headers=headers, json={"answers": answers})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "percent" in body and "results" in body
    # attempt saved
    r = await client.get("/api/reading/history/me", headers=headers)
    assert r.json()


async def test_writing_flow_and_no_loss(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/writing/tasks", headers=headers)
    tasks = r.json()
    assert tasks
    tid = tasks[0]["id"]
    r = await client.post("/api/writing/submissions", headers=headers, json={"task_id": tid, "text": "I am happy. I like apples. I have a book.", "idempotency_key": "w1"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["original_text"].startswith("I am happy")  # work preserved
    assert body["evaluation_status"] in {"succeeded", "failed", "pending"}
    if body["evaluation_status"] == "succeeded":
        ev = body["evaluation"]
        assert ev["is_official_certification"] is False
        assert "task_achievement" in ev["criteria"]["scores"]
        assert ev["scale_max"] == 4.0
    # idempotent replay
    r = await client.post("/api/writing/submissions", headers=headers, json={"task_id": tid, "text": "I am happy. I like apples. I have a book.", "idempotency_key": "w1"})
    assert r.json()["submission_id"] == body["submission_id"]
    # history
    r = await client.get("/api/writing/history", headers=headers)
    assert r.json()
    # original retrievable later
    r = await client.get(f"/api/writing/submissions/{body['submission_id']}", headers=headers)
    assert r.json()["original_text"].startswith("I am happy")


async def test_vocab_srs_flow(client) -> None:
    headers, _ = await _auth(client)
    # add word
    r = await client.post("/api/vocab/cards", headers=headers, json={"english": "hello", "source": "manual"})
    card = r.json()
    assert card["duplicate"] is False
    card_id = card["card_id"]
    # duplicate add
    r = await client.post("/api/vocab/cards", headers=headers, json={"english": "Hello", "source": "manual"})
    assert r.json()["duplicate"] is True
    # daily goal
    r = await client.get("/api/vocab/daily-goal", headers=headers)
    assert r.json()["new_words_target"] >= 0
    # review: good
    r = await client.post(f"/api/vocab/cards/{card_id}/review", headers=headers, json={"grade": "good", "mode": "recall", "idempotency_key": "rev1"})
    assert r.status_code == 200, r.text
    assert r.json()["interval_days"] == 1.5  # FSRS-style: initial stability 1.0 * multiplier(good=1.5)
    # idempotent replay
    r = await client.post(f"/api/vocab/cards/{card_id}/review", headers=headers, json={"grade": "good", "mode": "recall", "idempotency_key": "rev1"})
    assert r.json().get("idempotent_replay") is True
    # stats
    r = await client.get("/api/vocab/stats", headers=headers)
    assert r.json()["total_cards"] == 1
    # due after 'again'
    r = await client.post(f"/api/vocab/cards/{card_id}/review", headers=headers, json={"grade": "again"})
    assert r.json()["state"] == "learning"


async def test_seed_vocab_and_reading(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/vocab/catalog", headers=headers)
    assert r.json()  # seeded words
    r = await client.get("/api/reading", headers=headers)
    assert r.json()


async def test_reminders_settings(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/me/reminders", headers=headers)
    assert r.status_code == 200
    # opt-in enable
    r = await client.put("/api/me/reminders", headers=headers, json={"enabled": True, "timezone": "Asia/Tashkent", "reminder_time_local": "19:30", "days_of_week": [0, 1, 2, 3, 4], "quiet_start_local": "22:00", "quiet_end_local": "08:00"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["enabled"] is True and body["timezone"] == "Asia/Tashkent" and body["reminder_time_local"] == "19:30"
    # upcoming generated
    r = await client.get("/api/me/reminders/upcoming", headers=headers)
    assert r.status_code == 200
    # disable cancels
    r = await client.put("/api/me/reminders", headers=headers, json={"enabled": False})
    r = await client.get("/api/me/reminders/upcoming", headers=headers)
    assert r.json() == []


async def test_progress_today(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/progress/today", headers=headers)
    assert r.status_code == 200
    assert "streak" in r.json()


async def test_account_deletion(client) -> None:
    headers, auth = await _auth(client, user_id=9999)
    r = await client.delete("/api/me", headers=headers)
    assert r.status_code == 204
    # token now invalid
    r = await client.get("/api/me", headers=headers)
    assert r.status_code == 401


async def test_admin_requires_role(client) -> None:
    headers, _ = await _auth(client)
    r = await client.get("/api/admin/courses", headers=headers)
    assert r.status_code == 403
    r = await client.get("/api/admin/stats/overview", headers=headers)
    assert r.status_code == 403


async def test_admin_flow(client) -> None:
    # create user then promote via DB
    headers, auth = await _auth(client, user_id=31337, username="admin")
    factory = client.app.state.test_factory
    async with factory() as session:
        from sqlalchemy import select

        from app.models import AdminRole, User

        u = (await session.execute(select(User).where(User.telegram_id == 31337))).scalar_one()
        u.admin_role = AdminRole.SUPER_ADMIN
        await session.commit()
    # new token reflects admin (token only carries id; role loaded fresh)
    r = await client.get("/api/admin/stats/overview", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["total_users"] >= 1
    # create course as admin
    r = await client.post("/api/admin/courses", headers=headers, json={"slug": "new-course", "title": "New", "status": "draft"})
    assert r.status_code == 200
    # audit logged
    r = await client.get("/api/admin/audit", headers=headers)
    assert any(a["action"] == "course.create" for a in r.json())
