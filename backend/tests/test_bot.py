from __future__ import annotations

from app.bot.main import COMMANDS, _app_keyboard
from app.i18n import normalize_lang, t
from app.security import verify_webhook_secret


def test_commands_complete() -> None:
    names = {c.command for c in COMMANDS}
    assert {"start", "app", "help", "progress", "settings", "reminders", "vocab", "level"} <= names


def test_app_keyboard_opens_miniapp() -> None:
    kb = _app_keyboard("en")
    btn = kb.inline_keyboard[0][0]
    assert btn.web_app is not None and btn.web_app.url
    # no secrets in keyboard
    assert "token" not in (btn.web_app.url or "").lower()


def test_i18n_fallback() -> None:
    assert t("en", "open_app") == "Open app"
    assert t("ru", "open_app")
    assert t("uz", "open_app")  # partial uz falls back
    assert t("xx", "open_app") == "Open app"
    assert normalize_lang("ru-RU") == "ru"
    assert normalize_lang("fr") == "en"


def test_webhook_secret() -> None:
    assert verify_webhook_secret("s3cr3t", "s3cr3t")
    assert not verify_webhook_secret("bad", "s3cr3t")


def test_no_secret_in_client_bundle_concept() -> None:
    # bot token lives only in server settings; keyboard URL is public miniapp URL
    kb = _app_keyboard("en")
    assert "123456:TEST_TOKEN" not in (kb.inline_keyboard[0][0].web_app.url or "")
