"""Placement assessment scoring.

HONESTY: this is *not* IRT/Rasch, not CAT, and not psychometrically
calibrated on a representative sample. Items carry *assumed* difficulty and
(until a pilot fills pvalue/discrimination) no empirical statistics. The
result is a *preliminary placement estimate* with explicit confidence, never
an official CEFR certificate. See docs/assessment_methodology.md.

Scoring version: placement-scoring-v1 (assumed difficulty, heuristic confidence).
Phase 2 added placement-scoring-v2 which consumes pilot-calibrated item stats when present.

Per skill:
- objective items score 1/0; assumed-difficulty-weighted accuracy is computed
  (weight = 0.5 + difficulty).
- per-CEFR-bucket accuracies are recorded.
- skill level = highest CEFR bucket L such that accuracy(L) >= MIN_ACCURACY
  (and total(L) >= 1), with a guard that combined accuracy over buckets
  rank<=L >= FLOOR_ACCURACY; if no bucket passes, level = A1 estimate with
  low confidence... concretely the lowest bucket present, or "Pre-A1".
- a boundary/high level is reported when accuracy at L is in [MIN_ACCURACY,
  MIN_ACCURACY + BOUNDARY_BAND) or no higher-level items were administered.
- confidence grows with item count in the skill and accuracy stability; it is
  capped (e.g. <= 0.85) because items are not empirically calibrated.

Overall level = weighted mean of assessed skill ranks, rounded, then not
allowed to exceed (weakest assessed skill rank + 1); speaking/listening that
were not assessed are reported as such and make the profile explicitly
incomplete. Overall confidence is lowered when skills are missing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models import CEFR, Skill, cefr_rank

SCORING_VERSION = "placement-scoring-v1"  # assumed-difficulty fallback; used while items are uncalibrated
CALIBRATED_SCORING_VERSION = "placement-scoring-v2"  # uses pilot-calibrated item stats when available
MIN_ACCURACY = 0.6
FLOOR_ACCURACY = 0.5
BOUNDARY_BAND = 0.2
MAX_CONFIDENCE_UNCALIBRATED = 0.85  # honest cap while no empirical calibration exists
MAX_CONFIDENCE_CALIBRATED = 0.95  # only allowed when item stats are calibrated

CEFR_BY_RANK = {0: "Pre-A1", 1: "A1", 2: "A2", 3: "B1", 4: "B2", 5: "C1", 6: "C2"}
MAX_RANK = 6

# which skills feed the overall estimate; speaking counted only if assessed
CORE_SKILLS = [Skill.READING, Skill.LISTENING, Skill.USE_OF_ENGLISH, Skill.WRITING]


@dataclass
class ItemOutcome:
    skill: Skill
    cefr_level: str
    difficulty: float  # assumed difficulty 0..1 (or calibrated estimate)
    score: float  # 0..1
    max_score: float = 1.0
    discrimination: float | None = None  # calibrated 2PL discrimination; None = uncalibrated/assumed


@dataclass
class SkillResult:
    skill: Skill
    level: str
    level_high: str | None
    confidence: float
    items_total: int
    items_correct_weighted: float
    accuracy: float
    buckets: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    calibrated: bool = False


@dataclass
class PlacementResult:
    overall_level: str
    overall_level_high: str | None
    overall_confidence: float
    skills: list[SkillResult]
    assessed_skills: list[str]
    missing_skills: list[str]
    strong_skills: list[str]
    weak_skills: list[str]
    recommendations: list[str]
    scoring_version: str = SCORING_VERSION
    # honesty flags
    official_certificate: bool = False
    psychometrically_calibrated: bool = False
    note: str = ""


def _accuracy(correct: float, total: float) -> float:
    return correct / total if total > 0 else 0.0


def _item_weight(o: ItemOutcome) -> float:
    # calibrated items are weighted by pilot discrimination; uncalibrated use assumed difficulty weight
    if o.discrimination is not None and o.discrimination > 0:
        return min(2.5, max(0.5, o.discrimination))
    return 0.5 + max(0.0, min(1.0, o.difficulty))


def estimate_skill(outcomes: list[ItemOutcome], skill: Skill, *, calibrated: bool = False) -> SkillResult:
    items = [o for o in outcomes if o.skill == skill]
    n = len(items)
    calibrated_flag = calibrated or any(o.discrimination is not None for o in items)
    if n == 0:
        return SkillResult(
            skill=skill, level="not_assessed", level_high=None, confidence=0.0,
            items_total=0, items_correct_weighted=0.0, accuracy=0.0, notes=["not_assessed"], calibrated=False,
        )

    # assumed-difficulty-weighted accuracy (calibrated discrimination when stats exist)
    weight_sum = sum(_item_weight(o) for o in items)
    correct_weighted = sum(_item_weight(o) * (o.score / o.max_score if o.max_score else 0.0) for o in items)
    accuracy = _accuracy(correct_weighted, weight_sum)

    # per-bucket raw accuracy
    buckets: dict[int, dict[str, float]] = {}
    for o in items:
        rank = cefr_rank(o.cefr_level)
        b = buckets.setdefault(rank, {"correct": 0.0, "total": 0.0})
        b["total"] += o.max_score
        b["correct"] += o.score

    levels_present = sorted(buckets)
    lowest_present = levels_present[0]

    passed: list[int] = []
    for rank in levels_present:
        acc = _accuracy(buckets[rank]["correct"], buckets[rank]["total"])
        if acc >= MIN_ACCURACY:
            passed.append(rank)

    if passed:
        highest_passed = max(passed)
        # guard: combined accuracy over ranks <= highest_passed must clear FLOOR
        comb_total = sum(buckets[r]["total"] for r in levels_present if r <= highest_passed)
        comb_correct = sum(buckets[r]["correct"] for r in levels_present if r <= highest_passed)
        while highest_passed > lowest_present and _accuracy(comb_correct, comb_total) < FLOOR_ACCURACY:
            highest_passed -= 1
            comb_total = sum(buckets[r]["total"] for r in levels_present if r <= highest_passed)
            comb_correct = sum(buckets[r]["correct"] for r in levels_present if r <= highest_passed)
        level_rank = highest_passed
    else:
        level_rank = max(0, lowest_present - 1) if lowest_present > 0 else 0
        level_rank = min(level_rank, 1)  # unknown starts at Pre-A1/A1

    level = CEFR_BY_RANK[max(0, min(MAX_RANK, level_rank))]

    # boundary detection
    acc_at_level = _accuracy(buckets[level_rank]["correct"], buckets[level_rank]["total"]) if level_rank in buckets else 0.0
    higher_administered = any(r > level_rank for r in levels_present)
    boundary = MIN_ACCURACY <= acc_at_level < MIN_ACCURACY + BOUNDARY_BAND or not higher_administered
    if boundary and level_rank < MAX_RANK:
        nxt = CEFR_BY_RANK[level_rank + 1]
        level_high = nxt
        level_str = level
    else:
        level_high = None
        level_str = level

    # confidence: count + stability, capped (empirical cap only when calibrated, else honest uncalibrated cap)
    count_factor = min(1.0, n / 8.0)
    stability = 1.0 - abs(accuracy - 0.5) * 0.4
    confidence_cap = MAX_CONFIDENCE_CALIBRATED if calibrated_flag else MAX_CONFIDENCE_UNCALIBRATED
    confidence = round(min(confidence_cap, 0.3 + 0.5 * count_factor * stability), 2)

    return SkillResult(
        skill=skill,
        level=level_str,
        level_high=level_high,
        confidence=confidence,
        items_total=n,
        items_correct_weighted=round(correct_weighted, 3),
        accuracy=round(accuracy, 3),
        buckets={CEFR_BY_RANK.get(r, str(r)): v for r, v in buckets.items()},
        calibrated=calibrated_flag,
    )


def combine_overall(skills: list[SkillResult], *, speaking_assessed: bool = False) -> PlacementResult:
    assessed_core = [s for s in skills if s.skill in CORE_SKILLS and s.level != "not_assessed"]
    ranks = [cefr_rank(s.level) for s in assessed_core]

    speaking = next((s for s in skills if s.skill == Skill.SPEAKING), None)
    if speaking_assessed and speaking and speaking.level != "not_assessed":
        ranks.append(cefr_rank(speaking.level))
        assessed_skills = [s.skill.value for s in assessed_core] + [Skill.SPEAKING.value]
    else:
        assessed_skills = [s.skill.value for s in assessed_core]

    all_skills = [Skill.READING.value, Skill.LISTENING.value, Skill.USE_OF_ENGLISH.value, Skill.WRITING.value, Skill.SPEAKING.value]
    missing = [s for s in all_skills if s not in assessed_skills]

    if ranks:
        weights = [1.0] * len(ranks)
        mean = sum(r * w for r, w in zip(ranks, weights, strict=False)) / sum(weights)
        overall_rank = int(round(mean))
        # weakest-link guard: not above weakest+1
        overall_rank = min(overall_rank, min(ranks) + 1)
        overall_rank = max(0, min(MAX_RANK, overall_rank))
    else:
        overall_rank = 0

    overall_level = CEFR_BY_RANK[overall_rank]
    # boundary when any core skill sits at boundary or mean near rounding edge
    has_boundary = any(s.level_high for s in assessed_core)
    overall_high = CEFR_BY_RANK[min(MAX_RANK, overall_rank + 1)] if has_boundary and overall_rank < MAX_RANK else None

    # confidence
    mean_conf = sum(s.confidence for s in assessed_core) / len(assessed_core) if assessed_core else 0.0
    coverage_factor = len(assessed_core) / len(CORE_SKILLS)
    speaking_factor = 1.0 if speaking_assessed else 0.9
    overall_confidence = round(min(MAX_CONFIDENCE_UNCALIBRATED, mean_conf * coverage_factor * speaking_factor), 2)

    # strong / weak skills (relative to overall)
    ordered = sorted(assessed_core, key=lambda s: cefr_rank(s.level))
    weak = [s.skill.value for s in ordered[: max(1, len(ordered) // 3)] if cefr_rank(s.level) <= overall_rank]
    strong = [s.skill.value for s in ordered if cefr_rank(s.level) >= overall_rank][-max(1, len(ordered) // 3):]

    recommendations = _recommendations(ordered, overall_rank, missing, speaking_assessed)

    note = (
        "Preliminary placement estimate. Not an official certificate. "
        "Items are not yet statistically calibrated on a representative sample; "
        "confidence reflects item count and consistency only. "
    )
    if not speaking_assessed:
        note += "Speaking was not assessed; this profile is incomplete. "
    if Skill.LISTENING.value in missing:
        note += "Listening was not assessed (no audio items available); profile is incomplete. "

    return PlacementResult(
        overall_level=overall_level,
        overall_level_high=overall_high,
        overall_confidence=overall_confidence,
        skills=skills,
        assessed_skills=assessed_skills,
        missing_skills=missing,
        strong_skills=strong,
        weak_skills=weak,
        recommendations=recommendations,
        note=note,
    )


def _recommendations(ordered: list[SkillResult], overall_rank: int, missing: list[str], speaking_assessed: bool) -> list[str]:
    recs: list[str] = []
    if ordered:
        weakest = ordered[0]
        recs.append(f"Focus extra practice on {weakest.skill.value}.")
    recs.append(f"Start course material at {CEFR_BY_RANK[overall_rank]}; review lower-level items if unsure.")
    if any(s.level_high for s in ordered):
        recs.append("Some skills sit on a level boundary; reassess after more practice.")
    if not speaking_assessed:
        recs.append("Add a short speaking check later (voice note + transparent rubric) to complete the profile.")
    recs.append("Reassess after a reasonable interval (e.g. ~4 weeks) or a set volume of practice, not weekly.")
    return recs


def objective_answer_correct(item_correct: object, given: object) -> bool:
    """Compare answers robustly for objective items."""
    if item_correct is None:
        return False
    if isinstance(item_correct, str):
        return isinstance(given, str) and _norm(given) == _norm(item_correct)
    if isinstance(item_correct, list):
        if not isinstance(given, list):
            return False
        if len(given) != len(item_correct):
            return False
        return all(_norm(str(a)) == _norm(str(b)) for a, b in zip(given, item_correct, strict=False))
    if isinstance(item_correct, dict):
        if not isinstance(given, dict):
            return False
        return all(_norm(str(given.get(k, ""))) == _norm(str(v)) for k, v in item_correct.items())
    return given == item_correct


def _norm(s: str) -> str:
    return " ".join(s.strip().lower().split())


# CEFR enum re-export for convenience
__all__ = ["CEFR", "Skill", "SCORING_VERSION", "CALIBRATED_SCORING_VERSION", "MAX_CONFIDENCE_UNCALIBRATED", "MAX_CONFIDENCE_CALIBRATED", "estimate_skill", "combine_overall", "objective_answer_correct", "ItemOutcome", "SkillResult", "PlacementResult"]
