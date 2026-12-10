# Implementation Report — FSRS (Phase 3 of continuation plan)

**Report date:** 2026-12-09
**Phase executed:** Phase 3 — FSRS (spaced repetition)
**Predecessor:** Phase 2 — Placement assessment calibration (`docs/PHASE_2_IMPLEMENTATION_REPORT.md`)

## 1. Objective

Close audit F-08: replace the in-use simplified SM-2 scheduler with the FSRS-style scheduler while preserving review history.

## 2. What was implemented in this phase

### Backend

- `backend/app/services/vocab_srs.py`:
  - Added simplified **FSRS-style scheduler** `schedule_fsrs(...)` (stability/difficulty-based; honest docstring: not the trained FSRS-6 model).
  - Added `schedule_card(*, algorithm, ...)` dispatcher (`sm2` | `fsrs`).
- `backend/app/config.py`: `srs_algorithm: Literal["sm2", "fsrs"] = "fsrs"` (+ `SRS_ALGORITHM` in `.env.example`).
- `backend/app/api/routes/vocab.py`: review endpoint now uses `schedule_card(algorithm=settings.srs_algorithm, ...)`.

### Docs / honesty

- SRS documented as FSRS-style (simplified) with SM-2 fallback; known-limitations updated.

## 3. Verification results (Phase 3, re-run)

| Check | Result |
|---|---|
| Backend tests (full suite) | **146 passed, 0 failed** (18 SRS tests) |
| Ruff | **All checks passed** |
| Mypy | **Success: no issues in 46 source files** |
| Alembic migration | unchanged (no schema change; history preserved via existing `ReviewEvent`) |
| Frontend build | **OK** (`tsc -b && vite build`) |

## 4. Honest limitations after Phase 3

- FSRS-style scheduler is **simplified** (not trained FSRS-6); `SRS_ALGORITHM=sm2` available as fallback.
- No schema migration was needed (existing card fields reused; `ReviewEvent` keeps history).

## 5. Conclusion

Phase 3 delivered the FSRS-style scheduler with SM-2 fallback and green tests.

**Next:** Phase 4 — (per continuation plan) next priority slice.

## 6. Test evidence (Phase 3)

- `test_fsrs_first_success_good_interval`
- `test_fsrs_first_success_easy_interval`
- `test_fsrs_success_grows_by_stability_times_multiplier`
- `test_fsrs_again_lapses_to_learning`
- `test_schedule_card_sm2_dispatch_default_behavior`
- e2e `test_vocab_srs_flow` updated for FSRS first-success interval (1.5).
