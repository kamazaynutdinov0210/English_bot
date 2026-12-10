# Product requirements (MVP scope)

CEFR English-learning platform inside Telegram.

## Core principles
systematic not random; CEFR; adapt; clear why-score + improve; SRS not random; anti-spam; mobile; **reliable progress**; **not official cert**.

## MVP (implemented + tested; see final report)
- bot + Mini App + server auth + DB + migrations + config + logging + Docker dev + seed original content + i18n(en/ru/uz-partial)
- onboarding + consent + goal + profile + timezone + reminders opt-in
- placement (original multi-skill; honest confidence; per-skill; preliminary; reassess; Listening flag; **Speaking is not part of the placement test** — it is practised separately)
- courses + video lessons + provider abstraction + progress + captions/transcript + quiz + completion + vocab; admin CMS
- reading + scoring + history
- writing + transparent rubric + offline/LLM + saved + history + rewrite + appeal + no-loss
- **speaking + sessions + curated level-aware tasks + voice attempts + STT (optional) + rubric feedback + history + Telegram voice ingestion; attempt always saved, score never fabricated, pronunciation honestly unmeasured**
- vocabulary + visual (original SVG illustrations) + audio + IPA + SRS(FSRS-style, SM-2 fallback) + daily new-word goal + modes + stats + add-from-anywhere + dedupe
- daily goal + XP + streak + achievements + progress + idempotent
- reminders + scheduler + tz + quiet + pause + anti-spam + reliable
- admin roles + audit + secure upload + JSON export + analytics
- security + privacy + deletion + export
- tests + lint + typecheck + build + CI + docs

## Phase 2/3 (explicitly NOT claimed ready)
Psychometric calibration/CAT/IRT (pilot pending); richer adaptivity; more languages; Redis multi-instance; S3/managed video; offline-sync; leaderboards; teacher classrooms; payments; a CMS-managed speaking-task catalog (the catalog is code-curated today); phonetic pronunciation scoring. See deployment known-limitations.


