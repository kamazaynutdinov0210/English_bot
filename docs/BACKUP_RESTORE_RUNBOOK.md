# Backup & Restore Runbook — Telegram English Practice Platform

**Runbook date:** 2026-12-09
**Owner:** DevOps / Platform Engineering
**Frequency:** Daily incremental; full weekly; on-demand before major changes.

---

## 1. Scope

This runbook covers backup and restore procedures for the PostgreSQL database used by the Telegram English Practice Platform. It applies to all production deployments using the default Docker Compose setup or a standalone PostgreSQL instance.

**What is backed up:** All user data, content, audit logs, configuration, and session records stored in PostgreSQL.

**What is NOT backed up:** Docker volumes for media files (see Section 3), container logs, build artifacts. These are either ephemeral or covered by separate infrastructure procedures.

---

## 2. Prerequisites

| Tool | Version | Notes |
|---|---|---|
| `pg_dump` |comes with PostgreSQL 16 | Must match the server version or be newer |
| `psql` |comes with PostgreSQL 16 | Client CLI |
| `gzip` | standard | For compression |
| `zcat` | standard | For decompression |
| `sha256sum` | standard | For integrity verification |
| `python` | 3.12+ | For post-restore verification |

---

## 3. Media Files Consideration

The platform stores two types of media:

| Type | Location | Backup method |
|---|---|---|
| Speaking voice recordings (if `SPEAKING_STORE_AUDIO=yes`) | `./media/speaking/` (outside public tree) | Include in Docker volume backup; or rsync to separate backup host. |
| Video / lesson media | `./media/` or configured `MEDIA_DIR` | Include in Docker volume backup; verify separate from DB restore. |

**Important:** Database restore does NOT automatically restore media files. Media must be backed up separately and restored in parallel. If `SPEAKING_STORE_AUDIO=no` (default), voice files are not retained on disk and are only transcribed in memory — no backup needed.

---

## 4. Daily Database Backup (Cron Job)

Run this once per day, ideally at off-peak hours (e.g., 02:00 local time).

```bash
#!/bin/bash
# /usr/local/bin/daily_db_backup.sh
# Requires: .env loaded with POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB

set -euo pipefail

# Load environment (adjust path as needed)
# shellcheck disable=SC1091
[ -f .env ] && export $(grep -v '^#' .env | xargs)

# Generate timestamped filename
TIMESTAMP=$(date +"%Y_%m_%d_%H%M%S")
BACKUP_DIR="/backups/db"
mkdir -p "$BACKUP_DIR"

FILENAME="${BACKUP_DIR}/db_${TIMESTAMP}.sql.gz"

# Perform backup
pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    --no-owner --no-acl \
    | gzip > "$FILENAME"

# Verify dump is non-empty
if [ ! -s "$FILENAME" ]; then
    echo "ERROR: pg_dump produced empty output for ${POSTGRES_DB}" >&2
    exit 1
fi

# Compute checksum for integrity
CHECKSUM=$(sha256sum "$FILENAME" | awk '{print $1}')
echo "db_${TIMESTAMP}.sql.gz SHA256: ${CHECKSUM}" >> "${BACKUP_DIR}/checksums.txt"

# Rotate: keep last 7 daily backups, delete older
find "$BACKUP_DIR" -name "db_*.sql.gz" -mtime +7 -delete

echo "Backup completed: ${FILENAME}"
```

### 4.1 Docker Compose Integration

If using Docker Compose, run the backup from the host, targeting the postgres service:

```bash
# From the project root
docker compose exec postgres pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl | gzip > /local/backups/db_$(date +%Y_%m_%d_%H%M%S).sql.gz
```

Or, more safely, dump from the host using the service name:

```bash
pg_dump -h localhost -p 5432 -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-acl | gzip > /backups/db_$(date +%Y_%m_%d_%H%M%S).sql.gz
```

---

## 5. On-Demand (Manual) Backup

Before any major change (deployment, migration, content import):

```bash
# From the project root, with .env loaded
TIMESTAMP=$(date +"%Y_%m_%d_%H%M%S")
pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    --no-owner --no-acl | gzip > "/backups/db_manual_${TIMESTAMP}.sql.gz"

# Verify
sha256sum "/backups/db_manual_${TIMESTAMP}.sql.gz"
```

---

## 6. Restore Procedure (From a Backup)

**Warning:** Restoring overwrites the current database. All data since the backup timestamp will be lost. Follow the steps exactly.

### 6.1 Prepare the Target Database

```bash
# Option A: Create a fresh database (recommended for safety)
psql -U "${POSTGRES_USER}" -c "DROP DATABASE IF EXISTS ${POSTGRES_DB}; CREATE DATABASE ${POSTGRES_DB};"

# Option B: Use an existing database (drops all data — ensure you have a current backup first)
# psql -U "${POSTGRES_USER}" -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${POSTGRES_DB}';"
# psql -U "${POSTGRES_USER}" -c "DROP DATABASE ${POSTGRES_DB}; CREATE DATABASE ${POSTGRES_DB};"
```

### 6.2 Restore the Dump

```bash
# 1. Decompress the backup file
zcat "/backups/db_2026_12_09_02_00_00.sql.gz" > /tmp/db_restore.sql

# 2. Execute the SQL dump into the fresh database
psql -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -f /tmp/db_restore.sql

# 3. Run alembic migrations to bring schema to latest head
# (from the project root, with .env loaded)
docker compose exec api alembic upgrade head
# or, direct:
alembic upgrade head
```

### 6.3 Post-Restore Verification

After the restore and migration, verify the following:

```bash
# 1. Check that the app starts and imports OK
cd backend && python -c "from app.main import app; print('Import OK')"

# 2. Run a quick smoke test
docker compose exec api python -m pytest -p no:warnings -q -k "import"  # or specific test

# 3. Verify user data counts are reasonable
docker compose exec api python -c "
from app.db import get_session_factory
factory = get_session_factory()
async def check():
    async with factory() as s:
        from app.models import User, SpeakingAttempt, WritingEvaluation, VocabCard
        u = await s.execute(select(User))
        us = u.scalars().all()
        print(f'Users: {len(us)}')
        # Add more counts as needed
import asyncio; asyncio.run(check())
"

# 4. Run the full test suite (optional, may take time)
# docker compose exec api python -m pytest -p no:warnings -q
```

### 6.4 Media Restore (if applicable)

If you backed up speaking voice recordings or other media:

```bash
# Restore from a separate media backup (rsync or tar)
# Example: rsync -av /local/backups/media/ /path/to/project/media/
# Ensure correct ownership/permissions
chown -R postgres:postgres /path/to/project/media/  # or appropriate user
```

**Note:** If `SPEAKING_STORE_AUDIO=no` (default), no media backup is needed since voice files are not retained.

---

## 7. Restore Verification Checklist

- [ ] Database is mounted and accessible.
- [ ] `alembic upgrade head` runs without error.
- [ ] User can log in via Telegram initData (test with a test initData).
- [ ] Speaking sessions, attempts, and evaluations are intact (check counts).
- [ ] Vocabulary cards and SRS states are preserved.
- [ ] Writing evaluations and history are intact.
- [ ] Audit logs are present (if relevant for the restore point).
- [ ] Media files (if any) are in the expected location and accessible.
- [ ] Full test suite passes (at least the core tests: `test_initdata`, `test_account_deletion`, `test_srs_*`).
- [ ] No `FOREIGN KEY` constraint errors or data truncation visible in logs.

---

## 8. Emergency Restore (Point-in-Time / PITR)

If the platform experiences data corruption or accidental deletion and you need to restore to a specific point:

1. Identify the backup to restore from (use the checksums in `/backups/checksums.txt`).
2. Follow the standard restore procedure (Section 6), but **stop before** running `alembic upgrade head` if the migration introduced the corruption.
3. If point-in-time recovery is needed, use PostgreSQL's native WAL archiving or a cloud provider's backup feature (e.g., AWS RDS snapshots).
4. After restore, run `alembic history` to confirm the migration state, then `alembic upgrade head` to bring it to the current schema.
5. Verify data integrity using the checklist in Section 7.

---

## 9. Backup Retention Policy

| Backup Type | Retention | Storage |
|---|---|---|
| Daily database dump (full) | 30 days | `/backups/db/` on backup host |
| Weekly full database dump | 12 weeks | `/backups/db/` on backup host (separate folder) |
| Manual backups (before major changes) | Keep until next change + 30 days | `/backups/db/` |
| Media files (speaking audio, videos) | 90 days or per policy | Separate backup host or cloud storage |
| Checksums file (`checksums.txt`) | Rotate with backups | `/backups/` |

---

## 10. Who to Contact

- **Platform Outage:** DevOps on-call (PagerDuty/Slack #ops-alerts).
- **Database Corruption:** Platform Lead + DBA.
- **Backup Failure:** Automated alert if `daily_db_backup.sh` exits non-zero (monitor cron logs or sentry).

--- 

## Appendix A: Example Cron Entry for Daily Backup

```cron
# m h  dom mon dow   command
0 2 * * * /bin/bash /path/to/project/daily_db_backup.sh >> /var/log/db_backup.log 2>&1
```

---

## Appendix B: Verify Backup Integrity (One-Command Check)

```bash
# From the project root, with backups present
ls -lh /backups/db/  # list daily backups
sha256sum -c /backups/checksums.txt  # verify all checksums match
```

--- 