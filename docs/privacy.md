# Privacy Policy (template — have legal review before production)

## Data we collect
Telegram id, username/name (if shared), language, timezone, learning goal/level estimates, consents, learning activity (no hidden tracking), vocabulary/progress, writing originals + evaluations, **speaking transcripts + rubric evaluations (and, only if the owner enables storage, the voice recording itself)**, reminder prefs, notification ledger, admin audit (for admins). Minimal.

## Use
Provide learning, personalization, reminders, progress, security, abuse prevention. Not sold. Not used for hidden tracking.

## AI
If enabled, writing text is sent to a configured LLM provider for teaching feedback, and voice recordings are sent to a configured speech-to-text provider for transcription (minimal, no extra personal data; the provider's terms apply). Offline mode sends nothing external. The learning assistant is off unless `ASSISTANT_PROVIDER=llm`; then the messages a learner types, any lesson or reading text they ask about, their level estimate and interface language are sent to the LLM provider. No name or Telegram id is sent, and conversations are not stored on the server. When the speech provider is unavailable the attempt is still saved and simply receives **no score** — no fabricated evaluation is produced.

## Voice recordings (speaking)
By default the voice file is **not written to disk** (`SPEAKING_STORE_AUDIO=false`): it is transcribed and discarded. If the owner enables storage, recordings are written outside the publicly served `/media` tree (`SPEAKING_AUDIO_DIR`), are refused if that path resolves inside the media directory, expire after `SPEAKING_AUDIO_RETENTION_DAYS`, and are **deleted with the account**. The transcript and the rubric evaluation are always retained as learning data and are included in the account export.

## Sharing
Only service providers necessary (Telegram, hosting, DB, optional LLM, media). 

## Rights
Access, export, correct, delete account (cascade — including speaking sessions, attempts, evaluations and any stored voice files), withdraw consent, disable reminders, set quiet hours. 

## Retention
Account data until deletion; backups retained per ops policy; notification ledger for reliability; audit for security; voice recordings only if storage is enabled, for at most `SPEAKING_AUDIO_RETENTION_DAYS`.

## Security
Encryption in transit; secrets protected; access control; no secret logging. See [security.md](security.md).

> **Not legal advice.** Provide your real operator details + jurisdiction before launch.
