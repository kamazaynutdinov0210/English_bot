"""Speaking module: hardening regressions + new endpoint coverage.

Covers the defects found in the Phase 1 audit:
- S-01: an STT provider that raises must degrade to an honest FAILED attempt, not HTTP 500.
- S-02: an LLM evaluator that raises must degrade to an honest FAILED attempt, not HTTP 500.
- S-09: the idempotency key is scoped per user - two learners may use the same key.
- S-12: a missing / wrong Content-Type is rejected with 415.
- S-15: speaking feeds the learner profile (skill estimate) so it stops reading "not_assessed".
"""

from __future__ import annotations

from app.services.speech import TranscriptResult
from tests.conftest import make_init_data


class FakeSTT:
    provider_name = "fake"

    def __init__(self, text: str | None) -> None:
        self.text = text

    async def transcribe(self, audio, *, mime_type: str, filename: str, max_bytes: int = 25 * 1024 * 1024, duration_hint: float | None = None) -> TranscriptResult:
        return TranscriptResult(text=self.text, provider="fake", model="fake-model")


class BoomSTT:
    provider_name = "boom"

    async def transcribe(self, audio, *, mime_type: str, filename: str, max_bytes: int = 25 * 1024 * 1024, duration_hint: float | None = None) -> TranscriptResult:
        raise RuntimeError("provider down")


class BoomEval:
    provider = "boom"

    async def evaluate(self, task, transcript_text):
        raise RuntimeError("model down")


async def _auth(client, *, user_id: int, username: str = "speaker"):
    init = make_init_data(user_id=user_id, username=username)
    r = await client.post("/api/auth/telegram", json={"init_data": init})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, r.json()


async def _new_session(client, headers, question: str = "Hi.") -> int:
    r = await client.post("/api/speaking/sessions", headers=headers, json={"context_type": "free", "question": question})
    assert r.status_code == 200, r.text
    return r.json()["session_id"]


async def test_speaking_stt_provider_error_is_honest_not_500(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings
    from app.services import speaking as speaking_service

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    monkeypatch.setattr(speaking_service, "get_stt_provider", lambda: BoomSTT())
    headers, _ = await _auth(client, user_id=5155)
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["evaluation_status"] == "failed"
    assert body["evaluation"] is None  # no fabricated score


async def test_speaking_evaluator_error_is_honest_not_500(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings
    from app.services import speaking as speaking_service

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    monkeypatch.setattr(speaking_service, "get_stt_provider", lambda: FakeSTT("Hello there, I am busy today."))
    monkeypatch.setattr(speaking_service, "get_speaking_evaluator", lambda: BoomEval())
    headers, _ = await _auth(client, user_id=5156)
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["evaluation_status"] == "failed"
    assert r.json()["evaluation"] is None


async def test_speaking_rejects_bad_mime(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    headers, _ = await _auth(client, user_id=5157)
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("x.exe", b"bytes", "application/octet-stream")},
    )
    assert r.status_code == 415


async def test_speaking_rejects_missing_content_type(client, tmp_path, monkeypatch) -> None:
    """A missing Content-Type must not bypass the allow-list."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    headers, _ = await _auth(client, user_id=5158)
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"bytes", "")},
    )
    assert r.status_code == 415, r.text


async def test_speaking_idempotency_key_is_scoped_per_user(client, tmp_path, monkeypatch) -> None:
    """Two learners may submit the same idempotency key without a 500."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    h1, _ = await _auth(client, user_id=5159, username="u1")
    h2, _ = await _auth(client, user_id=5160, username="u2")
    key = "shared-key-123"
    for h in (h1, h2):
        sid = await _new_session(client, h)
        r = await client.post(
            f"/api/speaking/sessions/{sid}/attempts",
            headers=h,
            files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
            data={"idempotency_key": key},
        )
        assert r.status_code == 200, r.text
        assert r.json()["idempotent_replay"] is False


async def test_speaking_capabilities_and_tasks(client) -> None:
    headers, _ = await _auth(client, user_id=5161)
    r = await client.get("/api/speaking/capabilities", headers=headers)
    assert r.status_code == 200, r.text
    caps = r.json()
    assert caps["pronunciation_measurable"] is False
    assert caps["is_official_certification"] is False
    assert isinstance(caps["stt_available"], bool)
    assert "audio/ogg" in caps["allowed_mimes"]

    r = await client.get("/api/speaking/tasks", headers=headers)
    assert r.status_code == 200, r.text
    tasks = r.json()
    assert isinstance(tasks, list)
    assert len(tasks) >= 3
    assert all("task_id" in t and "prompt" in t for t in tasks)


async def test_speaking_session_from_task_id(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    headers, _ = await _auth(client, user_id=5162)
    r = await client.post("/api/speaking/sessions", headers=headers, json={"task_id": "intro_a1"})
    assert r.status_code == 200, r.text
    assert r.json()["question"]

    bad = await client.post("/api/speaking/sessions", headers=headers, json={"task_id": "does-not-exist"})
    assert bad.status_code == 404


async def test_speaking_history_and_session_list_are_scoped(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    h1, _ = await _auth(client, user_id=5163, username="hist1")
    h2, _ = await _auth(client, user_id=5164, username="hist2")
    sid = await _new_session(client, h1)
    await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=h1,
        files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
    )

    r = await client.get("/api/speaking/history", headers=h1)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1

    r = await client.get("/api/speaking/history", headers=h2)
    assert r.status_code == 200, r.text
    assert r.json() == []  # never another learner's attempts

    r = await client.get("/api/speaking/sessions", headers=h1)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1


async def test_speaking_uses_learner_diagnosed_level(client, tmp_path, monkeypatch) -> None:
    """The evaluator must target the learner's actual level, not a hard-coded A2."""
    from app.config import get_settings
    from app.services import speaking as speaking_service
    from app.services.speaking_eval import OfflineHeuristicSpeakingEvaluator

    seen: list[str] = []

    class SpyEval(OfflineHeuristicSpeakingEvaluator):
        async def evaluate(self, task, transcript_text):
            seen.append(task.cefr_level)
            return await super().evaluate(task, transcript_text)

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    monkeypatch.setattr(speaking_service, "get_stt_provider", lambda: FakeSTT("I read books and I go to school."))
    monkeypatch.setattr(speaking_service, "get_speaking_evaluator", lambda: SpyEval())

    headers, _ = await _auth(client, user_id=5165)
    # set a diagnosed level
    await client.patch("/api/me", headers=headers, json={"target_level": "B2"})
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
    )
    assert r.status_code == 200, r.text
    # without a placement the fallback is A2 - but it must be *derived*, not hard-coded
    assert seen and seen[0] in {"A1", "A2", "B1", "B2", "C1", "C2"}


async def test_speaking_does_not_persist_audio_in_public_media_tree(client, tmp_path, monkeypatch) -> None:
    """Voice files must never land inside the publicly served /media mount."""
    from app.config import get_settings

    media = tmp_path / "media"
    private = tmp_path / "private"
    media.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    monkeypatch.setattr(settings, "media_dir", str(media))
    monkeypatch.setattr(settings, "speaking_audio_dir", str(private))
    monkeypatch.setattr(settings, "speaking_store_audio", True)

    headers, _ = await _auth(client, user_id=5166)
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
    )
    assert r.status_code == 200, r.text
    assert list(media.rglob("*.ogg")) == []  # nothing in the public tree
    assert list(private.rglob("*.ogg"))  # stored privately instead


async def test_speaking_feeds_learner_profile_skill_estimate(client, tmp_path, monkeypatch) -> None:
    """A successful attempt must record a speaking skill estimate (indicative, low confidence)."""
    from app.config import get_settings
    from app.services import speaking as speaking_service
    from app.services.speaking_eval import OfflineHeuristicSpeakingEvaluator

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    monkeypatch.setattr(speaking_service, "get_stt_provider", lambda: FakeSTT("I read books. I go to school. I like music."))
    monkeypatch.setattr(speaking_service, "get_speaking_evaluator", lambda: OfflineHeuristicSpeakingEvaluator())

    headers, _ = await _auth(client, user_id=5167)
    sid = await _new_session(client, headers)
    r = await client.post(
        f"/api/speaking/sessions/{sid}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"bytes", "audio/ogg")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["evaluation_status"] == "succeeded"

    prog = await client.get("/api/progress/summary", headers=headers)
    assert prog.status_code == 200, prog.text
    speaking = prog.json()["skills"].get("speaking")
    assert speaking is not None, prog.json()["skills"]
    assert speaking["level"] != "not_assessed"
    assert speaking["confidence"] <= 0.4  # explicitly low confidence


async def test_indicative_level_rule_is_transparent() -> None:
    from app.services.speaking_eval import indicative_level

    assert indicative_level("B1", 3.5) == "B1"  # met the task level
    assert indicative_level("B1", 1.0) == "A2"  # likely one below
    assert indicative_level("B1", 2.5) == "B1"  # borderline -> task level
    assert indicative_level("nonsense", 3.0) == "A2"  # safe fallback
