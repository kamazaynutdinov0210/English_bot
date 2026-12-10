# Telegram commands

| command | action |
|---|---|
| `/start` | onboarding + open Mini App |
| `/app` | open Mini App (+fallback link) |
| `/help` | help + support |
| `/progress` | streak, XP, learned, due, level |
| `/settings` | open settings in app |
| `/reminders [on\|off]` | reminder settings; quick toggle |
| `/vocab` | open vocabulary/review |
| `/level` | current preliminary CEFR profile |
| `/speak [task_id]` | sends a speaking prompt; the next **voice message** is transcribed and answered with honest feedback |

Bot uses `set_my_commands`, `set_webhook`, Mini App `web_app` button + `WebAppInfo`, fallback, error handler, per-user rate limit, i18n. Bot doesn't duplicate complex Mini App UI. Can't deliver to users who blocked the bot / before first interaction (Telegram policy).

## Speaking over Telegram (`/speak`)

The bot accepts Telegram **voice messages** for speaking practice:

1. `/speak` (optionally `/speak travel_b1`) → the bot replies with a curated prompt and a suggested duration.
2. The user replies with a voice message.
3. The bot downloads the voice, runs it through the same STT → evaluation pipeline as the Mini App, and replies with the rubric scores, strengths and next steps.

Honesty rules apply exactly as in the Mini App:

- Without a configured speech-to-text provider the bot says the voice was received but feedback is unavailable — **it never invents a score**.
- Pronunciation is reported as *not measured* (text-only transcription).
- The result is teaching feedback, **not an official CEFR certificate**.
- Oversized voice messages are rejected with a clear message.

Not exhaustive if UX/provider adds more; core set implemented + tested (no live token).
