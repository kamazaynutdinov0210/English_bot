# Content authoring

## Licensing (hard rules)

Only **original** or **properly licensed** material. **Never** copy YouTube videos, paywalled texts, textbooks, copyrighted audio/images; **never** scrape; never download/re-host third-party media without rights; keep `source`, `license`, `attribution`, `license_note`. Seeded content = original-for-project. No official-cert claims.

## Vocabulary card checklist

English, normalized key, part of speech, **simple definition**, translation per interface language, example (en) + translation, collocations, CEFR, topics, IPA **only if verified** (`ipa_verified`), pronunciation audio (original/licensed; nullable + graceful fallback), image **original/licensed** helping meaning (not random decoration; contextual example for abstract), `source`/`license`, `asset_status`. Original TTS for seeds. Dedupe.

## Question quality (all types)

Unambiguous; exactly one correct (objective); no culture-dependent tricks; measures communicative ability not trivia; explanation; CEFR + subskill; difficulty; source/license; no reliance on un-stated facts; true/false/**not-given** explained; short-answer accepted variants. Lesson questions can `video_timestamp_sec`.

## Lesson checklist

Title, description, objective, CEFR, topic, duration, video source + **license** + embed flag + captions + transcript, taught vocab, pre-tasks, quiz (varied types), explanations, completion threshold (`min_watch_ratio`,`require_quiz_pass`,`quiz_pass_ratio`), order, publish state, source. Don't claim attention from watch %.

## Reading checklist

CEFR-adapted lex/grammar, length recorded, type, topic, varied questions, explanations, source/license; reveal answers only after attempt; suggested vocab; no answers pre-finish.

## Writing checklist

Instruction, text type, target CEFR, recommended length, time, constraints, **rubric `writing-rubric-v1`**, optional source/image (licensed), scoring not official. (See writing_eval.)

## Admin workflow

Create → review → publish; unpublish/archive; reorder; audit-logged. **Secure upload**: mime+size validated; safe name; stored under media; **no arbitrary URL fetch (SSRF-safe)**. **Import/export**: JSON **and** CSV vocabulary export/import implemented (both transactional — a rejected import never partially writes); schema/unique-id validation; imports are all-or-nothing so a published course cannot be corrupted.

The CMS UI (Mini App → Admin) exposes: Overview, Courses, Lessons (+ video source + quiz questions), Reading (+ questions), Writing, Vocabulary (+ import/export), Media (upload/list), Writing appeals, Users & roles, Audit. Every action calls an audited backend endpoint; the UI never hides a rule the API enforces.

## Original generated media

`app/seed/generate_media.py`: original TTS WAV + original MP4 (no external downloads; Windows SAPI + bundled ffmpeg; skippable; transcript fallback).

It also generates **original SVG vocabulary illustrations** (`assets/images/word_<key>.svg`) via `python -m app.cli generate-media`:

- **Concrete words** (apple, house, airport…) → a picture card: large glyph + the word + a short definition.
- **Abstract words** (opinion, decision, approach…) → a **context card**: glyph + the example sentence, because a decorative picture would not help the learner grasp the meaning. The abstract set is `CONTEXT_WORDS` in `generate_media.py`.

Each SVG carries `role="img"` and an `aria-label`, and all text is XML-escaped. Illustrations are deterministic (CRC32-based palette) so re-running the generator does not churn the assets.

## Vocabulary card checklist (updated)

Required for a **seeded** word: `english`, `ipa` (in `/…/` notation), `ipa_verified: true`, `part_of_speech`, `definition_en`, `translations`, `example_en`, `example_translations`, `cefr_level`, `topics`, `emoji`. The seeder backfills `ipa`/`image_url`/`image_alt`/`asset_status` on existing rows, but only for `source: "original"` items — administrator and imported words are never overwritten, and user-added words are never given a fabricated IPA or image.



