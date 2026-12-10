# Notifications & reminders

Opt-in. Not spammy. Local time + **IANA tz + DST**. Honest delivery.

## Types

daily_reminder, review_due, goal_reminder, inactivity, lesson_incomplete, new_content, milestone. Defaults: **notifications off**; per-type toggles; sensible defaults once enabled.

## Settings

enabled; time (local HH:MM); days-of-week; tz (or detect+confirm); per-type; **quiet hours**; **pause_until**; max_per_day anti-spam; opt-out fully. Changing settings **cancels stale** + **regenerates**.

## Reliability

Durable `notification_jobs`. states scheduled→sending→sent/failed/cancelled. **UNIQUE idempotency_key**. **retry** bounded + exponential `next_retry_at`. **stale `sending` recovery**. **recheck** user+pref+toggle+pause+quiet+dynamic-condition at send. **ledger** `notification_logs`. **anti-spam** per-day. Telegram **429 retry_after**; **403 blocked** → disable + cancel; 5xx/network retry; rate-limit note. User-blocked not promised delivery. 

## Scheduling

compute user-local candidate per date → convert to UTC (DST-correct); quiet-hours shift; review reminder only if due; goal reminder; inactivity; key `type:user:local_date`. 

## Run

`python -m app.worker.main` (one instance MVP; idempotent + recovery safe). 

## Limitations

in-memory→DB; single worker recommended; can't guarantee delivery (Telegram policy/blocked); no night sending (quiet); not re-promise. **Not verified against live Telegram** here (fake sender + signed tests).
