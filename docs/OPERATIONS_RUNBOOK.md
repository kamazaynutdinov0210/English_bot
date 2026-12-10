# Operations Runbook — Telegram English Practice Platform

**Runbook date:** 2026-12-09
**Audience:** On-call engineers, DevOps, Platform administrators.
**Scope:** Day-to-day operations, incident response, routine maintenance, and emergency procedures.

---

## 1. Daily Operations

### 1.1 Morning Check (08:00 local time)

Perform the following each morning to ensure the platform is healthy:

```bash
# 1. Verify all Docker services are up
docker compose ps

# Expected output (example):
# Name            Command             State           Ports
# -----------------------------------------------------------------------
# postgres        "docker-entrypoint.sh postgres"   running   5432/tcp
# api             "uvicorn app.main:app --port 8000"   running   0.0.0.0:8000->8000/tcp
# bot             "python -m app.bot.webhook"   running
# worker          "python -m app.worker.main"   running
# frontend        "serve -s build"   running   0.0.0.0:5173->5173/tcp
# nginx           "nginx -g 'daemon on; master on;'"   running   0.0.0.0:443->443/tcp

# 2. Check health endpoints
curl -sSf http://localhost:8000/health/ready && echo "READY OK" || echo "READY FAIL"
curl -sSf http://localhost:8000/health/live && echo "LIVE OK" || echo "LIVE FAIL"

# 3. Check recent logs for errors (last 24h)
docker compose logs --tail=50 api | grep -i "ERROR" | tail -20
docker compose logs --tail=50 worker | grep -i "ERROR" | tail -20
```

### 1.2 User-Facing Issues

| Symptom | Likely Cause | Action |
|---|---|---|
| Users can't open Mini App | TLS cert expired / DNS misconfigured | Verify `MINIAPP_URL`; check nginx error logs; renew cert. |
| Bot not responding | Webhook not set / polling mode issue | Check `BOT_MODE`; re-register webhook with BotFather if needed. |
| "initData invalid" for all users | Clock skew / TTL expired | Verify server time sync (NTP); check `initData` max_age enforcement. |
| Voice messages not transcribing | STT provider misconfigured | Check `STT_API_BASE` / `STT_API_KEY` in `.env`; view worker logs. |
| Writing evaluation always offline | LLM key missing | Check `LLM_API_BASE` / `LLM_API_KEY`; or set `SPEAKING_EVAL_PROVIDER=llm`. |
| Rate limit exceeded (single user) | Burst traffic | Throttle per-user actions; check for looped submissions. |

### 1.3 Database Health

```bash
# Check connection count
docker compose exec postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -c "SELECT count(*) FROM pg_stat_activity;"

# Check for long-running queries
docker compose exec postgres psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -c "
SELECT pid, state, query, query_start, now() - query_start AS duration
FROM pg_stat_activity
WHERE state = 'active'
ORDER BY duration DESC LIMIT 5;
"
```

---

## 2. Weekly Maintenance

### 2.1 Backup Rotation

- Verify the daily backup script ran successfully (check `/var/log/db_backup.log` or Docker logs).
- Confirm old backups were deleted per retention policy (30 days daily, 12 weeks weekly).
- Run `sha256sum -c /backups/checksums.txt` to verify backup integrity.

### 2.2 Dependency Updates

```bash
# Check for available pip updates (safety first)
pip list --outdated 2>/dev/null | grep -E "^(fastapi|uvicorn|aiogram|sqlalchemy|alembic|httpx)" || echo "No outdated core deps"

# Run safety check
pip list --outdated 2>/dev/null | safety check || echo "No high-severity CVEs found in installed packages"
```

### 2.3 Log Rotation Check

- Confirm Docker log sizes are reasonable (`docker compose logs --tail=1`).
- Check that `docker-compose.yml` has `logging: options max-size: 10m max-file: 3` or equivalent.

---

## 3. Incident Response

### 3.1 Service Outage (API / Bot / Worker Not Responding)

1. **Confirm:** `docker compose ps` — identify which service is not `running`.
2. **Restart:** `docker compose restart <service-name>`.
3. **Inspect logs:** `docker compose logs <service-name>` — look for OOM, crash loops, DB connection errors.
4. **If DB-related:** Check PostgreSQL connectivity; verify `pg_isready`; check for long-running transactions blocking others.
5. **If external API-related** (Whisper, LLM): Check credential validity; rate limits; network connectivity.
6. **Report:** Notify team via #ops-alerts with `SERVICE_DOWN` tag; document time of incident, symptoms, and resolution.

### 3.2 Database Corruption or Data Loss

1. **Stop writes:** If possible, drain new user traffic or put platform in maintenance mode.
2. **Restore from backup:** Follow the `BACKUP_RESTORE_RUNBOOK.md` Section 6.
3. **Verify:** Run the verification checklist from that runbook.
4. **Post-incident:** Review what caused the corruption; add safeguards if needed (e.g., stricter migration gates).

### 3.3 Security Incident (Suspected breach, leaked token, brute-force attempt)

1. **Immediate:** Rotate the affected credential (e.g., `BOT_TOKEN`, `WEBHOOK_SECRET`, `SECRET_KEY`).
2. **Audit:** Check recent logs for suspicious activity (`docker compose logs api | grep -i "ERROR"`; check firewall).
3. **Contain:** Block the offending IP at the reverse proxy level; revoke active sessions if JWT revocation is implemented.
4. **Restore:** If data was modified illegitimately, restore from the last known-good backup.
5. **Report:** File a security incident report; update SECURITY_AUDIT.md with new findings.
6. **Post-incident:** Conduct a retrospective; update this runbook if processes changed.

### 3.4 Rate-Limit or Brute-Force Alerts

1. **Check:** `docker compose logs api | grep -i "429"` or rate-limit error messages.
2. **If too many failures:** Consider temporarily increasing the rate-limit threshold (not a fix for abuse, just for observation).
3. **If brute-force suspected:** Enable temporary IP blocking; review `test_initdata.py` for test coverage; implement lockout if not already present (see SECURITY_AUDIT.md F-09).
4. **Report:** Document in the daily log.

---

## 4. Deployment Procedures

### 4.1 Standard Deployment (New Version)

```bash
# 1. Pull / build the new images
docker compose down
docker compose pull     # or: docker compose build

# 2. Run migrations (if schema change)
docker compose exec api alembic upgrade head

# 3. Start the new stack
docker compose up -d

# 4. Wait and verify
sleep 10
docker compose ps
curl -sSf http://localhost:8000/health/ready

# 5. Run quick smoke tests
docker compose exec api python -m pytest -p no:warnings -q -x --timeout=60  # subset

# 6. If issues: docker compose down && docker compose up -d  (rollback to last known-good)
```

### 4.2 Rolling Deployment (Multiple Workers)

If running multiple API workers with Redis:

1. Deploy new workers one at a time.
2. Each worker must drain existing tasks before shutting down (graceful shutdown via SIGTERM).
3. Use Redis-backed rate limiting so new workers pick up the shared state immediately.
4. Verify health checks pass after each step.

### 4.3 Rollback

If a deployment introduces a critical bug:

```bash
# 1. Stop the current stack
docker compose down

# 2. Revert to the previous image tags (git checkout or docker pull previous)
#    or restore from backup of the database and data dirs

# 3. Redeploy the known-good stack
docker compose up -d

# 4. Verify health and run critical tests
```

---

## 5. User Data Export & Delete (GDPR / Privacy)

### 5.1 Export All Personal Data for a User

```bash
# From the project root, with .env loaded
docker compose exec api python -c "
import asyncio, json
from app.db import get_session_factory
from app.models import User, SpeakingAttempt, SpeakingEvaluation, VocabCard, WritingEvaluation, LearnerProfile

factory = get_session_factory()

async def export():
    async with factory() as s:
        # Example: export user data by user_id = 12345
        user_id = 12345
        from sqlalchemy import select
        user = (await s.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
        if not user:
            print(f'User {user_id} not found')
            return

        # Collect all related records
        result = {'user': {'id': user.id, 'username': user.username, 'registered_at': str(user.registered_at)}}

        # Speaking attempts
        attempts = (await s.execute(select(SpeakingAttempt).where(SpeakingAttempt.user_id == user_id))).scalars().all()
        result['speaking_attempts'] = [{'id': a.id, 'status': str(a.evaluation_status), 'created_at': str(a.created_at)} for a in attempts]

        # Speaking evaluations
        evals = (await s.execute(select(SpeakingEvaluation).where(SpeakingEvaluation.user_id == user_id))).scalars().all()
        result['speaking_evaluations'] = [{'id': e.id, 'score': e.overall_score, 'created_at': str(e.created_at)} for e in evals]

        # Vocabulary cards
        cards = (await s.execute(select(VocabCard).where(VocabCard.user_id == user_id))).scalars().all()
        result['vocab_cards'] = [{'id': c.id, 'word': c.word, 'learned': c.learned, 'created_at': str(c.created_at)} for c in cards]

        # Writing evaluations
        wevals = (await s.execute(select(WritingEvaluation).where(WritingEvaluation.user_id == user_id))).scalars().all()
        result['writing_evaluations'] = [{'id': w.id, 'score': w.overall_score, 'created_at': str(w.created_at)} for w in wevals]

        with open(f'/tmp/user_{user_id}_export.json', 'w') as f:
            json.dump(result, f, indent=2, default=str)
        print(f'Export written to /tmp/user_{user_id}_export.json')

asyncio.run(export())
"
```

### 5.2 Delete All Personal Data for a User

```bash
# From the project root, with .env loaded
docker compose exec api python -c "
import asyncio
from app.db import get_session_factory
from app.models import User, SpeakingAttempt, SpeakingEvaluation, VocabCard, WritingEvaluation

factory = get_session_factory()

async def delete():
    async with factory() as s:
        user_id = 12345
        # Delete in dependency order (children first due to FK constraints)
        await s.execute(SopingEvaluation.__table__.delete().where(SpeakingEvaluation.user_id == user_id))
        await s.execute(SpeakingAttempt.__table__.delete().where(SpeakingAttempt.user_id == user_id))
        await s.execute(VocabCard.__table__.delete().where(VocabCard.user_id == user_id))
        await s.execute(WritingEvaluation.__table__.delete().where(WritingEvaluation.user_id == user_id))
        await s.execute(User.__table__.delete().where(User.user_id == user_id))
        await s.commit()
        print(f'User {user_id} and all personal data deleted.')

asyncio.run(delete())
"
```

**Note:** The above is illustrative; the actual platform should have a dedicated admin API endpoint (`/api/admin/users/{id}/export-delete`) that performs these operations with proper authorization.

### 5.3 Account Deletion Flow (Existing Implementation)

The platform already has an account deletion flow — verify it works by:

1. Using the admin CMS `Users & roles` section to delete a test user.
2. Confirming the `test_account_deletion.py` test passes.
3. Verifying that the user's data is removed from all tables (SpeakingAttempt, SpeakingEvaluation, VocabCard, WritingEvaluation, User profile).
4. Checking that no orphaned records remain.

---

## 6. Monitoring & Alerting

| Metric | Threshold | Alert |
|---|---|---|
| API error rate (> 5xx) | > 5% in 5 min | PagerDuty `API_ERRORS` |
| Worker lag (queue size) | > 100 pending notifications | PagerDuty `WORKER_LAG` |
| DB connection pool exhaustion | > 80% of max_connections | PagerDuty `DB_CONNECTIONS` |
| Disk usage on `/backups` | > 90% | PagerDuty `BACKUP_DISK` |
| Certificate expiry (nginx) | < 7 days | PagerDuty `CERT_EXPIRY` |
| Bot webhook failures | > 5 in 1 min | PagerDuty `BOT_WEBHOOK` |

**Alert routing:** All alerts go to `#ops-alerts` Slack channel; on-call rotation via PagerDuty.

---

## 7. In-Use Commands Cheat Sheet

| Action | Command |
|---|---|
| Show running services | `docker compose ps` |
| View API logs | `docker compose logs api` |
| View worker logs | `docker compose logs worker` |
| View bot logs | `docker compose logs bot` |
| View frontend logs | `docker compose logs frontend` |
| Run migrations | `docker compose exec api alembic upgrade head` |
| Run test suite | `docker compose exec api python -m pytest -p no:warnings -q` |
| Check DB connections | `docker compose exec postgres psql -U \$POSTGRES_USER -d \$POSTGRES_DB -c \"SELECT count(*) FROM pg_stat_activity;\"` |
| Take manual backup | `pg_dump -U \$POSTGRES_USER -d \$POSTGRES_DB --no-owner --no-acl | gzip > /backups/db_manual_$(date +%Y_%m_%d_%H%M%S).sql.gz` |
| Restore from backup | `zcat /backups/db_2026_12_09_02_00_00.sql.gz | psql -U \$POSTGRES_USER -d \$POSTGRES_DB` |
| Export user data | `docker compose exec api python -c "...see export procedure above..."` |
| Delete user data | `docker compose api python -c "...see delete procedure above..."` |

---