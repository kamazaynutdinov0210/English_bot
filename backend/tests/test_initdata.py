from __future__ import annotations

import time

import pytest

from app.security import InitDataError, validate_init_data
from tests.conftest import TEST_BOT_TOKEN, make_init_data


def test_valid_init_data() -> None:
    data = make_init_data(user_id=999, username="alice")
    parsed = validate_init_data(data, TEST_BOT_TOKEN)
    assert parsed.user.id == 999
    assert parsed.user.username == "alice"
    assert parsed.auth_date > 0


def test_tampered_signature_rejected() -> None:
    data = make_init_data(tamper=True)
    with pytest.raises(InitDataError):
        validate_init_data(data, TEST_BOT_TOKEN)


def test_tampered_user_id_rejected() -> None:
    data = make_init_data(user_id=1)
    # attacker swaps user id after signing
    parts = dict(p.split("=", 1) for p in data.split("&"))
    import urllib.parse

    user = urllib.parse.unquote(parts["user"])
    user = user.replace('"id":1', '"id":999')
    parts["user"] = urllib.parse.quote(user)
    forged = "&".join(f"{k}={v}" for k, v in parts.items())
    with pytest.raises(InitDataError):
        validate_init_data(forged, TEST_BOT_TOKEN)


def test_wrong_bot_token_rejected() -> None:
    data = make_init_data()
    with pytest.raises(InitDataError):
        validate_init_data(data, "999999:WRONG")


def test_expired_auth_date_rejected() -> None:
    old = int(time.time()) - 10_000
    data = make_init_data(auth_date=old)
    with pytest.raises(InitDataError):
        validate_init_data(data, TEST_BOT_TOKEN, ttl_seconds=3600)


def test_future_auth_date_rejected() -> None:
    data = make_init_data(auth_date=int(time.time()) + 10_000)
    with pytest.raises(InitDataError):
        validate_init_data(data, TEST_BOT_TOKEN)


def test_missing_hash_rejected() -> None:
    with pytest.raises(InitDataError):
        validate_init_data("auth_date=1&user=%7B%22id%22%3A1%7D", TEST_BOT_TOKEN)


def test_user_id_not_taken_from_arbitrary_field() -> None:
    # a user_id field outside verified `user` must not be trusted
    data = make_init_data(user_id=5, extra={"user_id": "777"})
    parsed = validate_init_data(data, TEST_BOT_TOKEN)
    assert parsed.user.id == 5


def test_session_token_roundtrip_and_tamper() -> None:
    from app.security import issue_session_token, verify_session_token

    secret = "x" * 32
    tok = issue_session_token(secret, user_id=7, telegram_id=42, ttl_seconds=60)
    payload = verify_session_token(secret, tok)
    assert payload["sub"] == 7
    body, sig = tok.rsplit(".", 1)
    with pytest.raises(InitDataError):
        verify_session_token(secret, body + "." + "A" * len(sig))
    with pytest.raises(InitDataError):
        verify_session_token("y" * 32, tok)


def test_expired_session() -> None:
    from app.security import issue_session_token, verify_session_token

    secret = "x" * 32
    tok = issue_session_token(secret, user_id=7, telegram_id=42, ttl_seconds=60, now=1000.0)
    with pytest.raises(InitDataError):
        verify_session_token(secret, tok, now=1000.0 + 3600)


def test_webhook_secret() -> None:
    from app.security import verify_webhook_secret

    assert verify_webhook_secret("secret", "secret")
    assert not verify_webhook_secret("nope", "secret")
    assert not verify_webhook_secret(None, "secret")
    assert verify_webhook_secret(None, "")  # not configured
