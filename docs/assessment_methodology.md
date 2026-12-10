# Placement assessment methodology (honest)

## What it is

A **preliminary placement estimate**, **not** an official CEFR certificate, **not** a validated psychometric instrument. CEFR alignment is by content/methodology design; **no representative-sample pilot has been run**; items carry *assumed* difficulty; empirical `pvalue`/`discrimination` are NULL until calibration. **Not CAT/IRT/Rasch.** Confidence is heuristic, capped (≤0.85 while uncalibrated; ≤0.95 only when calibrated item stats exist). **Speaking is not part of the placement test** — it is practised separately (see [api.md](api.md#speaking)) and feeds an *indicative*, low-confidence (≤0.4) skill estimate with `source="learning"`; that estimate **never** changes the placement result and is not a certification. Listening needs audio (original TTS shipped; missing → not assessed). Original items; **not** copied; no culture-only knowledge; no ambiguous/double-key items (quality rules in [content_authoring.md](content_authoring.md)).

## Coverage

CEFR **Pre-A1…C2** where justified; skills **Reading, Listening, Use of English, Writing**; **Speaking is not part of the placement test** (it is practised separately and reported as an indicative, low-confidence estimate with `source="learning"`, never a certification); Listening needs audio (original generated TTS shipped; missing → not assessed). Original items; **not** copied; no culture-only knowledge; no ambiguous/double-key items (quality rules in [content_authoring.md](content_authoring.md)).

## Per-item stored fields

id, skill, CEFR, subskill, type, prompt, media, options/rubric, correct answer (objective), explanation, scoring rubric (open), assumed difficulty, source, license, post-pilot stats. Correct answers **never** exposed before attempt completion; revealed after.

## Scoring versions

- `placement-scoring-v1` — **default (uncalibrated)**: assumed-difficulty-weighted accuracy; per-CEFR buckets; highest-passed-bucket level with floor guard; boundary band; confidence from item count + stability, capped at `MAX_CONFIDENCE_UNCALIBRATED = 0.85.
- `placement-scoring-v2` — **calibrated path**: used when administered items carry pilot calibration stats (`discrimination`/`pvalue`); accuracy weighted by calibrated discrimination when available; confidence capped at `MAX_CONFIDENCE_CALIBRATED = 0.95`; per-skill `calibrated` flag + attempt/profile `scoring_version` record which path produced the result. Until an empirical pilot populates stats, results stay on `v1` with honest labeling.

## Scoring `placement-scoring-v1`

- objective 1/0; open Writing scored 0..1 via transparent `writing-rubric-v1`.
- **assumed-difficulty-weighted** accuracy; per-CEFR buckets recorded.
- skill level = highest CEFR bucket `L` with accuracy≥0.6 & total≥1, guard combined accuracy(rank≤L)≥0.5; **boundary** range when accuracy∈[0.6,0.8) or no higher items; confidence from item count + stability, capped.
- **overall** = weighted mean of assessed skills, weakest-link guard (not above weakest+1), boundary; not above/only grammar; missing skills reported; Speaking/Listening incompleteness noted.
- **not** official; **not** calibrated; result includes `note`, `missing_skills`, `strong/weak`, `recommendations`, `scoring_version`, extra-tasks suggestion if confidence low; **reassess** ~4 weeks or after volume (not weekly).

## Writing in placement

Same `writing-rubric-v1`; provider recorded; original text + scores + explanation stored; clearly *not official*; offline basic → lower confidence.

## Progress vs placement

Distinguish **preliminary**, **per-skill**, **overall**, **confidence**, **learning progress**; progress metrics aren't mixed into a hidden score.

## Calibration roadmap

Pilot original items on a representative sample; item analysis (p-value, discrimination, reliability); CEFR expert alignment; boundary setting; exclude bad items; only then consider **IRT/Rasch/CAT**; interval re-assessment; separate Speaking. **Phase 2 implemented the calibrated scoring path (`placement-scoring-v2`) + honest confidence semantics; empirical pilot data collection and expert review remain pending.** Track in admin `assessment-items/problem-report`.
