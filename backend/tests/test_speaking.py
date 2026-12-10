"""Speaking module tests (Phase 1)."""

from __future__ import annotations

import pytest

from app.services.speaking_eval import (
    OfflineHeuristicSpeakingEvaluator,
    SpeakingEvalValidationError,
    SpeakingTaskInfo,
    validate_speaking_output,
)
from app.services.speech import TranscriptResult, UnavailableSTTProvider
from tests.conftest import make_init_data


class FakeSTT:
    provider_name = "fake"

    def __init__(self, text: str | None) -> None:
        self.text = text

    async def transcribe(self, audio, *, mime_type: str, filename: str, max_bytes: int = 25 * 1024 * 1024, duration_hint: float | None = None) -> TranscriptResult:
        return TranscriptResult(text=self.text, provider="fake", model="fake-model")


async def _auth(client, *, user_id: int, username: str = "speaker"):
    init = make_init_data(user_id=user_id, username=username)
    r = await client.post("/api/auth/telegram", json={"init_data": init})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, r.json()


async def test_speaking_unavailable_stt_marks_failed_no_eval(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    headers, _ = await _auth(client, user_id=5152)
    r = await client.post("/api/speaking/sessions", headers=headers, json={"context_type": "free", "question": "Describe your morning."})
    assert r.status_code == 200, r.text
    session_id = r.json()["session_id"]
    r = await client.post(
        f"/api/speaking/sessions/{session_id}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"fake-audio-bytes", "audio/ogg")},
        data={"idempotency_key": f"speak-unavail-{session_id}"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["evaluation_status"] == "failed"
    assert body["evaluation"] is None
    assert "unavailable" in (body["feedback"] or "").lower()
    assert body["idempotent_replay"] is False


async def test_speaking_submit_evaluates_and_idempotent_replay(client, tmp_path, monkeypatch) -> None:
    from app.config import get_settings
    from app.services import speaking as speaking_service
    from app.services.speaking_eval import OfflineHeuristicSpeakingEvaluator

    monkeypatch.setattr(get_settings(), "media_dir", str(tmp_path))
    monkeypatch.setattr(speaking_service, "get_stt_provider", lambda: FakeSTT("Hello, I can meet on Friday. Because I am busy. Thanks."))
    monkeypatch.setattr(speaking_service, "get_speaking_evaluator", lambda: OfflineHeuristicSpeakingEvaluator())

    headers, _ = await _auth(client, user_id=5153)
    r = await client.post("/api/speaking/sessions", headers=headers, json={"context_type": "free", "question": "Describe your weekend."})
    assert r.status_code == 200, r.text
    session_id = r.json()["session_id"]

    key = f"speak-ok-{session_id}"
    r = await client.post(
        f"/api/speaking/sessions/{session_id}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"fake-audio-bytes", "audio/ogg")},
        data={"idempotency_key": key},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["evaluation_status"] == "succeeded", body
    ev = body["evaluation"]
    assert ev is not None
    assert ev["provider"] == "offline-heuristic"
    assert ev["rubric_version"] == "speaking-rubric-v1"
    assert ev["is_official_certification"] is False
    assert ev["scale_max"] == 4.0
    scores = ev["criteria"]["scores"]
    assert set(scores) >= {"task_completion", "fluency", "pronunciation", "grammar", "vocabulary", "coherence"}
    assert scores["pronunciation"] is None
    assert 0 <= ev["overall_score"] <= 4

    # idempotent replay: same key returns same attempt, no duplicate eval
    r = await client.post(
        f"/api/speaking/sessions/{session_id}/attempts",
        headers=headers,
        files={"audio": ("voice.ogg", b"fake-audio-bytes", "audio/ogg")},
        data={"idempotency_key": key},
    )
    assert r.status_code == 200, r.text
    body2 = r.json()
    assert body2["idempotent_replay"] is True
    assert body2["attempt_id"] == body["attempt_id"]
    assert body2["message"] == "Attempt already submitted."


async def test_speaking_session_not_found_isolation(client) -> None:
    headers, _ = await _auth(client, user_id=5154)
    r = await client.get("/api/speaking/sessions/987654", headers=headers)
    assert r.status_code == 404


async def test_speaking_unavailable_provider_unit() -> None:
    res = await UnavailableSTTProvider().transcribe(b"x", mime_type="audio/mpeg", filename="v.ogg")
    assert res.text is None
    assert res.provider == "unavailable"


async def test_offline_heuristic_speaking_scores_and_honesty() -> None:
    ev = OfflineHeuristicSpeakingEvaluator()
    task = SpeakingTaskInfo(question="Describe your weekend.", context_type="free", cefr_level="A2")
    res = await ev.evaluate(task, "I like music. I go to school. I read books.")
    assert res.provider == "offline-heuristic"
    assert res.task_completion >= 0 and res.task_completion <= 4
    assert res.pronunciation is None  # text-only -> honest
    assert res.official_certification is False
    assert res.disclaimer
    assert 0 <= res.overall_score <= 4


def test_validate_speaking_output_ok_and_rejects() -> None:
    ok = {
        "task_completion": 3,
        "fluency": 2,
        "coherence": 2,
        "grammar": 3,
        "vocabulary": 3,
        "pronunciation": None,
        "comments": {},
        "strengths": ["clear"],
        "errors": [],
        "recommendations": ["practice"],
        "follow_ups": ["repeat"],
        "overall_score": 2.5,
    }
    out = validate_speaking_output(ok)
    assert out["task_completion"] == 3
    assert out["pronunciation"] is None
    with pytest.raises(SpeakingEvalValidationError):
        validate_speaking_output({"task_completion": 3})
    clamped = validate_speaking_output({
        "task_completion": 99,
        "fluency": -1,
        "coherence": 0,
        "grammar": 0,
        "vocabulary": 0,
        "pronunciation": None,
        "comments": {},
        "strengths": [],
        "errors": [],
        "recommendations": [],
        "follow_ups": [],
        "overall_score": 50,
    })
    assert clamped["task_completion"] == 4.0
    assert clamped["fluency"] == 0.0
