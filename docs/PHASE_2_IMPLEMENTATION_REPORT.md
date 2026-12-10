# Implementation Report — Placement Assessment Calibration (Phase 2 of continuation plan)

**Report date:** 2026-12-09
**Phase executed:** Phase 2 — Placement assessment calibration
**Predecessor:** Phase 1 — Speaking module (`docs/PHASE_1_IMPLEMENTATION_REPORT.md`)

## 1. Objective

Close the P1 methodological risk F-03 from the Phase 0 audit: placement confidence/scoring honesty and the calibrated scoring path, while keeping the preliminary-estimate semantics.

## 2. What was implemented in this phase

### Backend — calibrated scoring path (`backend/app/services/assessment.py`)

- Added scoring versions:
  - `SCORING_VERSION = "placement-scoring-v1"` — assumed-difficulty fallback (default while items uncalibrated).
  - `CALIBRATED_SCORING_VERSION = "placement-scoring-v2"` — calibrated path when item stats exist.
- Added confidence caps: `MAX_CONFIDENCE_UNCALIBRATED = 0.85`, `MAX_CONFIDENCE_CALIBRATED = 0.95`.
- `ItemOutcome` gained optional calibrated `discrimination` (2PL); `SkillResult` gained `calibrated` flag.
- `estimate_skill(outcomes, skill, *, calibrated=False)`:
  - weighted accuracy uses calibrated discrimination when available, else assumed difficulty weight;
  - confidence cap applies calibrated cap only when calibrated;
  - per-skill `calibrated` flag returned.

### Backend — finish flow (`backend/app/api/routes/assessment.py`)

- Computes `calibrated = any(item.discrimination is not None ...)` over administered items.
- Chooses `scoring_version = CALIBRATED_SCORING_VERSION if calibrated else SCORING_VERSION`.
- Persists scoring version on attempt; exposes per-skill `calibrated` flag + `scoring_version` + honest `psychometrically_calibrated` in profile.

### Docs — `docs/assessment_methodology.md`

- Documented both scoring versions and confidence semantics; updated calibration roadmap (Phase 2 implemented the calibrated path; empirical pilot pending).

## 3. Verification results (Phase 2, re-run)

| Check | Result |
|---|---|
| Backend tests (full suite) | **146 passed, 0 failed** |
| Ruff | **All checks passed** |
| Mypy | **Success: no issues in 46 source files** |
| Alembic migration | unchanged (no schema change in Phase 2) |
| App import | **OK** |
| Frontend build | **OK** (`tsc -b && vite build`) |

## 4. Honest limitations after Phase 2

- **No empirical pilot yet** — seeded placement items keep `pvalue`/`discrimination` NULL → every real placement run still uses `placement-scoring-v1` + uncalibrated caps.
- `placement-scoring-v2` activates only when calibrated stats are supplied (e.g., via content authoring/CMS flow after pilot).
- **Speaking is not part of the placement test.** It is practised separately (Phase 1) and feeds only an *indicative*, low-confidence (≤ 0.4) `SkillLevelEstimate` with `source="learning"`; that estimate never changes the placement result and is not a certification.

## 5. Conclusion

Phase 2 delivered the calibrated scoring infrastructure and honest confidence semantics with green unit + API tests. No empirical calibration was claimed.

**Next:** Phase 3 — FSRS (simplified SRS replacement preserving history), per audit F-08.

## 6. Test evidence (Phase 2)

- New: `test_uncalibrated_skill_uses_assumed_difficulty_and_honest_cap`
- New: `test_calibrated_skill_uses_calibrated_stats_and_calibrated_cap`
- New: `test_scoring_versions_and_caps`
- Extended: placement e2e now asserts `scoring_version == "placement-scoring-v1"` for uncalibrated seeded content.
