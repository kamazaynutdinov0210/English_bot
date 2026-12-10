"""Speech-to-text provider abstraction (Speaking module).

Provider-agnostic design: the same speaking workflow depends on a
`SpeechToTextProvider` protocol. Two implementations exist:

- `WhisperSTTProvider`: OpenAI-compatible audio transcription endpoint.
  Returns transcript text; pronunciation features are not produced by this
  text-only provider, so pronunciation remains honestly unmeasured unless a
  provider with phonetic signals is plugged in later.
- `UnavailableSTTProvider`: honest fallback when no STT provider is configured
  or not usable. Returns no transcript -> the speaking flow must not fabricate
  an evaluation; the attempt is marked failed gracefully and can be retried.

The bot layer (Phase 5) will feed Telegram voice bytes (OGG/OPUS/M4A/MP3/WAV)
through this provider; the API layer accepts uploaded audio through the same
abstraction.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class TranscriptResult:
    text: str | None
    language: str | None = None
    provider: str = "unavailable"
    model: str | None = None
    duration_seconds: float | None = None
    pronunciation_features: dict | None = None  # populated by phonetic providers later
    error: str | None = None


class SpeechToTextProvider(Protocol):
    """Contract for speech-to-text. Implementations must not fabricate text."""

    provider_name: str

    async def transcribe(self, audio: bytes, *, mime_type: str, filename: str, max_bytes: int = 25 * 1024 * 1024, duration_hint: float | None = None) -> TranscriptResult:
        """Return transcript (text) for the audio bytes, or no text on failure."""
        ...


class WhisperSTTProvider:
    """OpenAI-compatible `/audio/transcriptions` caller (multipart file upload)."""

    provider_name = "whisper"

    def __init__(self, *, api_base: str, api_key: str, model: str, timeout_seconds: float = 30.0, max_bytes: int = 25 * 1024 * 1024) -> None:
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_bytes = max_bytes

    async def transcribe(self, audio: bytes, *, mime_type: str, filename: str, max_bytes: int = 25 * 1024 * 1024, duration_hint: float | None = None) -> TranscriptResult:
        import httpx

        if len(audio) > max_bytes:
            return TranscriptResult(text=None, provider=self.provider_name, error="audio_too_large")
        # A provider outage / bad key / non-JSON reply must degrade to "no transcript",
        # never bubble up as a 500 that would lose the learner's attempt.
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                files = {"file": (filename or "voice", audio, mime_type or "audio/mpeg")}
                resp = await client.post(
                    f"{self.api_base}/audio/transcriptions",
                    files=files,
                    data={"model": self.model},
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            return TranscriptResult(text=None, provider=self.provider_name, error=f"stt_error: {exc}")
        text = payload.get("text") if isinstance(payload, dict) else None
        return TranscriptResult(
            text=str(text) if isinstance(text, str) and text.strip() else None,
            provider=self.provider_name,
            model=str(payload.get("model")) if isinstance(payload, dict) else self.model,
            duration_seconds=duration_hint,
        )


class UnavailableSTTProvider:
    """Honest fallback: no transcription possible -> no text -> no evaluation."""

    provider_name = "unavailable"

    async def transcribe(self, audio: bytes, *, mime_type: str, filename: str, max_bytes: int = 25 * 1024 * 1024, duration_hint: float | None = None) -> TranscriptResult:
        return TranscriptResult(text=None, provider=self.provider_name, error="speech transcription provider is not configured")


def get_stt_provider() -> SpeechToTextProvider:
    """Provider selected via settings; defaults to the honest unavailable fallback."""
    from app.config import get_settings

    s = get_settings()
    if s.stt_provider == "whisper" and s.stt_api_base and s.stt_api_key:
        return WhisperSTTProvider(api_base=s.stt_api_base, api_key=s.stt_api_key, model=s.stt_model, timeout_seconds=s.stt_timeout_seconds, max_bytes=s.stt_max_bytes)
    return UnavailableSTTProvider()


def allowed_audio_mimes() -> list[str]:
    from app.config import get_settings

    return [m.strip() for m in get_settings().allowed_audio_mimes.split(",") if m.strip()]
