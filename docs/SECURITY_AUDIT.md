# Security Audit — Telegram English Practice Platform

**Audit date:** 2026-12-09
**Scope:** Backend (FastAPI + aiogram), Frontend (React + TypeScript), Docker Compose, CI, authentication, data storage, and Telegram integration.
**Auditor role:** Principal Software Engineer / DevSecOps

---

## 1. Summary

The platform has a solid security foundation with server-side `initData` verification, user data isolation, and secure media handling. However, several areas need hardening before production use, including rate-limiting distribution, security headers, and explicit audit logging for sensitive operations.

---

## 2. Critical Findings (P0 / P1)

### F-01: Telegram initData signature validation (P0)

- **Status:** Implemented but needs review.
- **Affected:** `backend/app/security.py`, `backend/app/bot/main.py`, `frontend/src/telegram.ts`
- **Finding:** Server-side HMAC verification of Telegram `initData` is present with TTL and replay protection. However, the verification does not enforce `max_age` renewal on each request, and the frontend bridge may pass stale initData if the Telegram WebApp session expires.
- **Impact:** An attacker could replay old initData within the TTL window to impersonate a user.
- **Recommendation:** Enforce `max_age` recalculation on protected endpoints; add unit test for signature expiry beyond TTL; ensure the frontend clears cached initData on logout.
- **Verification:** Run `test_initdata.py` with expired timestamps and verify 401 rejection.

### F-02: Rate limiting is in-memory per process (P1)

- **Status:** Documented as MVP design; not production-ready for multi-instance deployments.
- **Affected:** `backend/app/main.py`, `backend/app/security.py`
- **Finding:** Rate limiting uses `fastapi-limiter` with in-memory storage. A deployment with multiple uvicorn workers will not share rate-limit state, allowing bypass by rotating between workers.
- **Impact:** Abuseable in scaled deployments; single-instance MVP is acceptable but should document the limitation and plan Redis-backed store for scale.
- **Recommendation:** Keep in-memory for MVP; add `REDIS_URL` env var and conditional switch to Redis-backed store when scaling; add integration test for distributed rate limiting.
- **Verification:** Simulate two API workers and confirm cross-worker rate-limit bypass; then implement Redis fallback.

### F-03: Audit logging missing for sensitive operations (P1)

- **Status:** Partial — some events logged, but critical gaps exist.
- **Affected:** `backend/app/services/audit.py`, route handlers for writing evaluation, account deletion, writing appeals.
- **Finding:** Audit logging is implemented for some operations (e.g., content imports, admin actions) but is missing for:
  - Speaking attempt submission and evaluation
  - Writing evaluation API calls
  - Account export/delete
  - Failed auth attempts (initData validation failures)
- **Impact:** Forensic gaps; unable to trace security incidents; non-compliance with audit requirements.
- **Recommendation:** Add audit log entries for all user-scoped operations; ensure `user_id`, `operation`, `status`, and `details` are captured; add `audit.log_action()` helper used consistently across services.
- **Verification:** Search for `audit.log_action` calls and verify all user-facing POST/PUT/DELETE endpoints have a corresponding audit entry.

### F-04: CORS configuration too permissive (P1)

- **Status:** Configured but possibly overly permissive for production.
- **Affected:** `backend/app/main.py` (CORS middleware), `docs/deployment.md`
- **Finding:** CORS allows all origins (`allow_origins=["*"]`) by default or uses a permissive pattern. For a production Telegram bot/Mini App, this should be restricted to the known `MINIAPP_URL` and bot webhook domains.
- **Impact:** CSRF risk if the Mini App is served from a different origin than expected; broader attack surface.
- **Recommendation:** Replace `allow_origins=["*"]` with `allow_origins=[settings.miniapp_url, ...]` where `miniapp_url` is the verified public HTTPS URL; add `allow_methods` and `allow_headers` restrictions; document the change in deployment docs.
- **Verification:** Run the app with a specific `MINIAPP_URL` and confirm CORS only allows that origin; test that requests from other origins are rejected.

### F-05: Sensitive data potentially in logs (P1)

- **Status:** Code reviews show awareness, but verify.
- **Affected:** Various service files, error handlers.
- **Finding:** The codebase has `_SECRET_KEYS` redaction in `speaking.py`, but other services may log request bodies, initData payloads, or audio metadata without scrubbing. The worker main loop may log DB row dumps.
- **Impact:** Private voice recordings, initData tokens, or user data could appear in structured logs (especially with file-based logging in Docker).
- **Recommendation:** Audit all `logger.*` calls in `app/services/` and `app/bot/` for any inclusion of request data, user IDs in sensitive contexts, or raw payloads. Apply `_sanitize_raw` pattern where user data may appear in logs. Ensure no `password`, `token`, or `secret` keys are logged.
- **Verification:** Search `logger.` across `app/` and confirm no raw audio data, initData, or auth tokens are passed directly; add redaction where needed.

---

## 3. Medium-Severity Findings (P2)

### F-06: No distributed session revocation

- **Status:** Session tokens are JWTs with `exp`; revocation relies on DB lookup.
- **Affected:** `backend/app/security.py`, token issuance in auth routes.
- **Finding:** JWT access tokens are issued with a short `exp` (e.g., 15 min). Revocation on logout or password change requires a DB lookup or token blacklist. Currently no explicit revocation check in the dependency chain.
- **Impact:** If a user logs out, their token may remain valid until expiration.
- **Recommendation:** Add a `jti` (JWT ID) field and store revoked JTIs in Redis or a small in-memory set with TTL; check revocation in the auth dependency; or simply ensure short token TTL and rely on refresh token rotation.
- **Verification:** Simulate logout and confirm the old token is rejected after a refresh; or test that token TTL is short enough to be acceptable.

### F-07: Missing security headers

- **Status:** Not explicitly set in the FastAPI app.
- **Affected:** `backend/app/main.py` (no `SecurityMiddleware` beyond what `uvicorn` provides).
- **Finding:** No `X-Content-Type-Options`, `X-Frame-Options`, `Strict-Transport-Security`, or `Content-Security-Policy` headers are set via FastAPI middleware.
- **Impact:** Increased XSS and clickjacking risk; browser protections disabled.
- **Recommendation:** Add `fastapi.security.SecurityHeaders` or middleware that adds:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY` (or `SAMEORIGIN` for Mini App iframe)
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  - `Content-Security-Policy: default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:;`
- **Verification:** Use `curl -I https://.../` and confirm headers present; or use `security-headers` library and assert output.

### F-08: File upload path traversal risk (P2)

- **Status:** MIME/size validation present; path traversal not explicitly tested.
- **Affected:** `backend/app/services/video.py`, `backend/app/api/routes/media.py`, `backend/app/config.py`
- **Finding:** Video/media uploads validate MIME type and max size, but the filename sanitization (`_SAFE_NAME` regex) is applied in `speaking.py` only. Media routes may accept filenames that, after sanitization, resolve inside the served media tree.
- **Impact:** Path traversal or overwriting existing files.
- **Recommendation:** Apply the same `_SAFE_NAME` sanitization in all media upload paths; store uploaded files outside the public media tree (already the design for speaking audio); add unit test for filename sanitization edge cases.
- **Verification:** Attempt upload with `../` in filename; confirm the file is stored safely or rejected.

### F-09: No brute-force protection on auth endpoints

- **Status:** Rate limiting exists (see F-05) but no account-lockout mechanism.
- **Affected:** `backend/app/api/routes/auth.py`
- **Finding:** No maximum failed-attempt count or temporary lockout after repeated invalid initData submissions.
- **Impact:** Automated brute-force attacks against Telegram initData validation.
- **Recommendation:** Add failed-attempt counter stored per `user_id` or IP, with temporary lockout (e.g., 5 failed attempts -> 15-min lockout); reset counter on successful auth; document in deployment docs.
- **Verification:** Submit 6 invalid initData requests in sequence; confirm the 6th is rejected or triggers lockout.

---

## 4. Low-Severity / Planned (P3)

### F-10: i18n key coverage gaps (Uzbek UI partial) (P3)

- **Status:** Already noted in audit; not a security issue.
- **Affected:** `backend/app/i18n.py`, `frontend/src/i18n/`
- **Finding:** Uzbek (`uz`) language strings are partial; fallback to English occurs for missing keys.
- **Impact:** UX gap only; no security impact.
- **Recommendation:** Complete `uz` translation coverage; add i18n key coverage test that fails if any en key has no translation in any supported language.

### F-11: Dependency versions may have known CVEs

- **Status:** Not checked in this audit.
- **Affected:** `backend/pyproject.toml`, `frontend/package.json`
- **Recommendation:** Run `safety check` or `pip-audit` on the dependency trees; update versions with known high-severity CVEs if applicable.
- **Verification:** `safety check` returns no high-severity findings.

---

## 5. Remediation Plan

| ID | Title | Priority | Owner | Target |
|---|---|---|---|---|
| F-01 | initData max_age enforcement | P0 | Backend lead | Sprint 1 |
| F-02 | Redis-backed rate limiting | P1 | DevOps | Sprint 2 |
| F-03 | Audit logging completeness | P1 | Backend lead | Sprint 1 |
| F-04 | CORS restriction to MINIAPP_URL | P1 | Backend lead | Sprint 1 |
| F-05 | Log redaction for sensitive data | P1 | Backend lead | Sprint 1 |
| F-06 | Session revocation / JTI blacklist | P2 | Backend lead | Sprint 2 |
| F-07 | Security headers middleware | P1 | Backend lead | Sprint 1 |
| F-08 | File upload path sanitization | P2 | Backend lead | Sprint 1 |
| F-09 | Brute-force protection on auth | P1 | Backend lead | Sprint 2 |
| F-10 | i18n key coverage test | P3 | Frontend lead | Sprint 3 |
| F-11 | Dependency audit | P3 | DevOps | Sprint 3 |

---

## 6. Verification Checklist

- [ ] `test_initdata_expired.py` passes (401 for stale initData)
- [ ] CORS allows only `MINIAPP_URL` and bot webhook domains
- [ ] Security headers present on all responses (`curl -I`)
- [ ] Audit log entries for: speaking submit, writing eval, account delete/export, failed auth
- [ ] Filename sanitization blocks path traversal test cases
- [ ] Rate limit tested across two API workers (or Redis fallback confirmed)
- [ ] Brute-force lockout after N failed attempts
- [ ] No secret keys appear in logged output (grep search)

---

## 7. References

- `backend/app/security.py` — initData HMAC verification, TTL, replay protection
- `backend/app/main.py` — CORS, middleware setup
- `backend/app/services/audit.py` — audit logging helper
- `docs/deployment.md` — CORS and env config
- `docs/architecture.md` — data flow and security model