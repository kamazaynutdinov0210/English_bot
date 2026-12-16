"""Application configuration.

All secrets come from environment variables / .env. Nothing sensitive is
hardcoded. `.env.example` at repo root documents every variable.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "test", "production"]
BotMode = Literal["polling", "webhook", "disabled"]


def normalize_database_url(url: str) -> str:
    """Force the async driver SQLAlchemy needs.

    Hosting providers (Render, Heroku, Neon, ...) hand out ``postgres://`` or
    ``postgresql://`` URLs, which SQLAlchemy would open with the sync psycopg2
    driver (not installed). Rewrite them to ``postgresql+asyncpg://``. URLs that
    already name a driver (``postgresql+asyncpg://``, ``sqlite+aiosqlite://``)
    are returned unchanged.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+asyncpg://" + url[len(prefix):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # read .env from cwd or project root (works whether run from root or backend/)
        env_file=(".env", "../.env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: AppEnv = "development"
    app_name: str = "English Practice Platform"
    secret_key: str = "dev-insecure-secret-change-me"  # noqa: S105 - dev default, must be overridden in prod
    public_base_url: str = "http://localhost:8000"
    miniapp_url: str = "http://localhost:5173"

    # --- Database -------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./english_bot.db"
    # asyncpg example: postgresql+asyncpg://user:pass@localhost:5432/english
    db_echo: bool = False

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, v: str) -> str:
        return normalize_database_url(v)

    # --- Telegram -------------------------------------------------------
    bot_token: str = ""  # required to run the bot; never sent to frontend
    bot_mode: BotMode = "polling"
    webhook_url: str = ""  # e.g. https://api.example.com/telegram/webhook
    webhook_secret: str = ""  # X-Telegram-Bot-Api-Secret-Token
    webhook_path: str = "/telegram/webhook"
    bot_name: str = ""  # e.g. @MyEnglishBot; used for deep links
    support_contact: str = ""

    # initData validation
    init_data_ttl_seconds: int = 86_400
    init_data_clock_skew_seconds: int = 60
    strict_init_data_replay: bool = False  # reject identical initData reuse within TTL
    session_ttl_seconds: int = 86_400

    # --- Rate limiting --------------------------------------------------
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 20
    writing_submit_rate_limit_per_hour: int = 60

    # --- Writing evaluation --------------------------------------------
    writing_eval_provider: Literal["offline", "llm"] = "offline"
    llm_api_base: str = ""  # OpenAI-compatible base URL
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 30.0
    llm_max_input_chars: int = 4_000
    writing_rubric_version: str = "writing-rubric-v1"
    writing_prompt_version: str = "writing-eval-prompt-v1"

    # --- Speaking / speech-to-text ----------------------------------------
    speaking_rubric_version: str = "speaking-rubric-v1"
    speaking_prompt_version: str = "speaking-eval-prompt-v1"
    speaking_eval_provider: Literal["offline", "llm"] = "offline"
    stt_provider: Literal["whisper", "unavailable"] = "unavailable"  # STT backend; unavailable = honest fallback
    stt_api_base: str = ""  # OpenAI-compatible base URL for audio transcription
    stt_api_key: str = ""
    stt_model: str = "whisper-1"
    stt_timeout_seconds: float = 30.0
    stt_max_bytes: int = 25 * 1024 * 1024
    # Voice recordings are personal data. By default they are NOT kept on disk
    # (transcribed in memory, then discarded). Enabling this stores them OUTSIDE
    # the publicly served media tree, under a per-user directory.
    speaking_store_audio: bool = False
    speaking_audio_retention_days: int = 30
    speaking_audio_dir: str = "./private_audio"  # must NOT be inside media_dir

    # --- Notifications --------------------------------------------------
    notifications_enabled_default: bool = False  # opt-in: never enabled without consent
    scheduler_interval_seconds: int = 30
    notification_max_attempts: int = 5
    notification_retry_base_seconds: int = 60
    notification_batch_size: int = 100
    telegram_api_base: str = "https://api.telegram.org"
    telegram_send_rate_per_second: float = 20.0

    # --- Vocabulary / SRS ----------------------------------------------
    srs_retry_minutes_again: int = 10
    srs_algorithm: Literal["sm2", "fsrs"] = "fsrs"  # sm2 | fsrs (FSRS-style simplified scheduler; history preserved via ReviewEvent)
    daily_new_words_default: int = 5
    daily_new_words_min: int = 0
    daily_new_words_max: int = 100
    overdue_backlog_threshold: int = 50

    # --- i18n -----------------------------------------------------------
    default_interface_language: str = "en"
    supported_interface_languages: str = "en,ru,uz"  # uz UI strings partial; falls back to en

    # --- Media ----------------------------------------------------------
    media_dir: str = "./media"
    max_upload_bytes: int = 20 * 1024 * 1024
    allowed_video_mimes: str = "video/mp4,video/webm,video/quicktime"
    allowed_image_mimes: str = "image/png,image/jpeg,image/webp,image/svg+xml"
    allowed_audio_mimes: str = "audio/mpeg,audio/wav,audio/ogg,audio/mp4"

    # --- Privacy / admin ------------------------------------------------
    account_deletion_grace_days: int = 0
    initial_admin_telegram_ids: str = ""  # comma-separated telegram ids promoted to SUPER_ADMIN

    @property
    def supported_languages(self) -> list[str]:
        return [x.strip() for x in self.supported_interface_languages.split(",") if x.strip()]

    @property
    def initial_admin_ids(self) -> list[int]:
        out: list[int] = []
        for part in self.initial_admin_telegram_ids.split(","):
            part = part.strip()
            if part:
                try:
                    out.append(int(part))
                except ValueError:
                    continue
        return out

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def validate_production(self) -> None:
        """Fail fast on unsafe production configuration."""
        if not self.is_production:
            return
        problems = []
        if self.secret_key == "dev-insecure-secret-change-me" or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be set to a random value >=32 chars")
        if not self.bot_token:
            problems.append("BOT_TOKEN is required in production")
        if self.bot_mode == "webhook" and not (self.webhook_url.startswith("https://") and self.webhook_secret):
            problems.append("webhook mode requires https WEBHOOK_URL and WEBHOOK_SECRET")
        if problems:
            raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
