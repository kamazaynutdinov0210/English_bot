"""Security primitives.

Telegram Mini App authentication follows the official algorithm:
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

  secret_key   = HMAC_SHA256(key="WebAppData", msg=bot_token)
  data-check   = every field except `hash`, sorted by key, "k=v" joined by "\n"
  expected     = HMAC_SHA256(key=secret_key, msg=data-check).hexdigest()
  compare in constant time; verify `auth_date` freshness.

The Telegram user id is taken ONLY from verified initData; user-supplied ids
are never trusted. Session tokens issued after verification are short-lived,
HMAC-signed, and carry no secrets.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

# --------------------------------------------------------------------------
# initData validation
# --------------------------------------------------------------------------


class InitDataError(ValueError):
    """Raised when Telegram initData cannot be validated."""


@dataclass
class TelegramUser:
    id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    language_code: str | None = None
    is_premium: bool | None = None
    photo_url: str | None = None


@dataclass
class InitData:
    raw: dict[str, str]
    user: TelegramUser
    auth_date: int
    query_id: str | None = None
    hash: str = ""
    chat_type: str | None = None
    chat_instance: str | None = None
    signature: str | None = None
    extra: dict[str, str] = field(default_factory=dict)


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def parse_init_data(init_data: str) -> dict[str, str]:
    """Parse the URL-encoded initData query string into a dict."""
    parsed = urllib.parse.parse_qsl(init_data, keep_blank_values=True, strict_parsing=False)
    return dict(parsed)


def build_data_check_string(fields: dict[str, str]) -> str:
    """Sorted key=value lines joined by \n, excluding `hash`."""
    items = sorted((k, v) for k, v in fields.items() if k != "hash")
    return "\n".join(f"{k}={v}" for k, v in items)


def validate_init_data(
    init_data: str,
    bot_token: str,
    *,
    ttl_seconds: int = 86_400,
    clock_skew_seconds: int = 60,
    now: float | None = None,
) -> InitData:
    """Validate Telegram Mini App initData. Raises InitDataError on failure."""
    if not init_data:
        raise InitDataError("empty initData")
    if not bot_token:
        raise InitDataError("bot token not configured")

    fields = parse_init_data(init_data)
    received_hash = fields.get("hash", "")
    if not received_hash:
        raise InitDataError("missing hash")

    data_check_string = build_data_check_string(fields)
    secret = _secret_key(bot_token)
    expected = hmac.new(secret, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise InitDataError("signature mismatch")

    auth_date_raw = fields.get("auth_date")
    if not auth_date_raw or not auth_date_raw.isdigit():
        raise InitDataError("missing/invalid auth_date")
    auth_date = int(auth_date_raw)
    current = now if now is not None else time.time()
    if auth_date > current + clock_skew_seconds:
        raise InitDataError("auth_date in the future")
    if ttl_seconds > 0 and current - auth_date > ttl_seconds:
        raise InitDataError("auth_date expired")

    user_raw = fields.get("user")
    if not user_raw:
        raise InitDataError("missing user")
    try:
        user_obj = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise InitDataError("invalid user json") from exc
    if not isinstance(user_obj, dict) or "id" not in user_obj:
        raise InitDataError("invalid user")
    try:
        user_id = int(user_obj["id"])
    except (ValueError, TypeError) as exc:
        raise InitDataError("invalid user id") from exc

    user = TelegramUser(
        id=user_id,
        first_name=user_obj.get("first_name"),
        last_name=user_obj.get("last_name"),
        username=user_obj.get("username"),
        language_code=user_obj.get("language_code"),
        is_premium=user_obj.get("is_premium"),
        photo_url=user_obj.get("photo_url"),
    )
    known = {"hash", "auth_date", "user", "query_id", "chat_type", "chat_instance", "signature"}
    return InitData(
        raw=fields,
        user=user,
        auth_date=auth_date,
        query_id=fields.get("query_id"),
        hash=received_hash,
        chat_type=fields.get("chat_type"),
        chat_instance=fields.get("chat_instance"),
        signature=fields.get("signature"),
        extra={k: v for k, v in fields.items() if k not in known},
    )


# --------------------------------------------------------------------------
# Session tokens (HMAC-signed, short-lived). NOT JWT; opaque format.
# --------------------------------------------------------------------------

_SESSION_VERSION = 1


def _b64url(data: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(data: str) -> bytes:
    import base64

    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def issue_session_token(
    secret_key: str,
    *,
    user_id: int,
    telegram_id: int,
    ttl_seconds: int,
    now: float | None = None,
) -> str:
    current = int(now if now is not None else time.time())
    payload = {
        "v": _SESSION_VERSION,
        "sub": user_id,
        "tg": telegram_id,
        "iat": current,
        "exp": current + ttl_seconds,
        "nonce": secrets.token_hex(8),
    }
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64url(hmac.new(secret_key.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_session_token(secret_key: str, token: str, *, now: float | None = None) -> dict:
    try:
        body, sig = token.rsplit(".", 1)
    except ValueError as exc:
        raise InitDataError("malformed session token") from exc
    expected = _b64url(hmac.new(secret_key.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, sig):
        raise InitDataError("bad session signature")
    try:
        payload = json.loads(_b64url_decode(body))
    except (json.JSONDecodeError, ValueError) as exc:
        raise InitDataError("bad session payload") from exc
    current = now if now is not None else time.time()
    if payload.get("v") != _SESSION_VERSION:
        raise InitDataError("unsupported session version")
    if int(payload.get("exp", 0)) < current:
        raise InitDataError("session expired")
    return payload


# --------------------------------------------------------------------------
# Webhook verification
# --------------------------------------------------------------------------


def verify_webhook_secret(received: str | None, configured: str) -> bool:
    """Telegram sends X-Telegram-Bot-Api-Secret-Token; compare constant-time."""
    if not configured:
        return True  # webhook secret not configured (documented; recommended to set)
    if received is None:
        return False
    return hmac.compare_digest(received, configured)


# --------------------------------------------------------------------------
# Rate limiting (in-memory token bucket; per-process)
# --------------------------------------------------------------------------


class RateLimiter:
    """Fixed-window counter. Per-process; see docs/security.md for Redis note."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._windows: dict[str, tuple[int, float]] = {}

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        now = self._clock()
        count, reset = self._windows.get(key, (0, now + window_seconds))
        if now >= reset:
            count, reset = 0, now + window_seconds
        count += 1
        self._windows[key] = (count, reset)
        return count <= limit

    def reset(self, key: str) -> None:
        self._windows.pop(key, None)


# --------------------------------------------------------------------------
# Replay protection bookkeeping helpers
# --------------------------------------------------------------------------


def scoped_idempotency_key(user_id: int, entity_id: int, key: str | None) -> str | None:
    """Namespace a client key: the DB column is unique across all users."""
    if not key:
        return None
    return f"{user_id}:{entity_id}:{hashlib.sha256(key.encode()).hexdigest()}"


def replay_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def utcnow_naive() -> datetime:
    return datetime.utcnow()


def expires_at(ttl_seconds: int, now: datetime | None = None) -> datetime:
    base = now or datetime.utcnow()
    return base + timedelta(seconds=ttl_seconds)
