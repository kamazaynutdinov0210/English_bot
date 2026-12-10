# Security & privacy

Threat-modeled. Least privilege. No hidden tracking.

## Telegram auth (official)

`POST /api/auth/telegram` with raw `initData`. Server:
1. parse query;
2. **data-check-string** = all fields except `hash`, sorted, `k=v`, `\n`;
3. `secret = HMAC_SHA256("WebAppData", bot_token)`; `expected = HMAC_SHA256(secret, data-check-string)`; **constant-time compare**;
4. **auth_date TTL** + clock-skew; reject future;
5. **user id ONLY from verified payload**; never from arbitrary request field; **never trust `initDataUnsafe`** client-side for auth;
6. optional **replay** (`STRICT_INITDATA_REPLAY`); session issued after verify;
7. `schema`/size limits; no `initData` logged.

**Session**: short-lived HMAC-signed token (`sub`,`exp`,`nonce`); Bearer; no cookies → **CSRF-safe**; refresh by re-auth. 

**Webhook**: `X-Telegram-Bot-Api-Secret-Token` constant-time; `setWebhook secret_token`; 403 otherwise.

## Authorization / isolation

Every user-scoped query filters `user_id`. No reading/writing others' profiles/works/vocab/progress. Admin **role checks server-side**; `get_current_user` reloads user+role. **No client-trusted role**. 

## Roles matrix

See [roles.md](roles.md). Min privilege; PII view separate; role mgmt Super Admin; critical actions **audit-logged**.

## Secrets

`SECRET_KEY`, `BOT_TOKEN`, LLM key, DB creds, webhook secret: **env / secret manager; never frontend/git/logs**; `.env.example` empty; production `validate_production`; no secrets in error responses; logs scrubbed; **bot token never in bundle**.

## Input / injection

Pydantic validation + limits; **parameterized SQLAlchemy** (no raw SQL); **XSS-safe React**; CORS allowlist; **no arbitrary-URL fetch / SSRF**; **upload**: mime allowlist + size + safe name + no exec; **external URL** http/https only; **prompt-injection**: essay is DATA; system rubric separate; strict JSON validated; no secret output. 

## Rate limiting

Per-IP+route + per-user + auth + writing; 429; (in-memory MVP; Redis-ready).

## CSRF/XSS/SQLi/CSRF

Bearer (not cookies) → no CSRF surface; React escaping; `safe` URLs; ORM.

## Privacy / data

Minimal data; **consents** (terms+privacy+version); interface/learned separate; **no hidden tracking**; learning events privacy-safe; **export**; **account deletion + cascade**; blocked-bot handling; retention doc; **not official cert**; no AI-training claims. See [privacy.md](privacy.md).

### Voice recordings (speaking)

A voice recording is **personal data** and is handled as follows:

- **Not stored by default.** `SPEAKING_STORE_AUDIO=false` (the default) means the audio is transcribed in memory and then discarded; only the **transcript** and the evaluation are persisted.
- **Never in the public media tree.** `/media` is an unauthenticated `StaticFiles` mount. When retention *is* enabled, audio is written to `SPEAKING_AUDIO_DIR` (default `./private_audio`), and the server **refuses to store** it if that path resolves inside `MEDIA_DIR`.
- **Per-user naming and cleanup.** Retained files are named `{user_id}_{random}_{name}` and are deleted on **account deletion**.
- **Restricted upload.** Only the configured audio MIME allow-list is accepted (`415` otherwise, including a missing `Content-Type`), and the file size is capped (`413`).
- **Provider payloads are sanitized.** Raw provider responses are stripped of anything key/token/secret-like before being stored.
- **Transcripts are visible to the learner only** and are covered by the same export/delete rights as the rest of the profile.

## Production checklist

https; secrets; `APP_ENV=production`; `validate_production`; webhook secret; rate limits; backups+restore test; dependency scan (`pip-audit`, `npm audit`); no debug; security headers; least DB privs; audit review.

## Known

not penetration-tested; in-memory rate limit; replay optional; Telegram delivery not guaranteed; no external content licenses assumed.
