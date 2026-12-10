"""Speaking task catalog (curated, level-aware prompts).

All prompts are original, written for CEFR A1-B2 learners, and answerable in
30-90 seconds. The catalog is code-curated on purpose: a CMS-managed table is
a later phase (see docs/PRODUCTION_READINESS_AUDIT.md). Prompts are never
"tests" and never produce a certification - they are practice prompts.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SpeakingTask:
    id: str
    prompt: str
    cefr_level: str
    context_type: str = "free"
    seconds_hint: int = 45
    keywords: tuple[str, ...] = ()


SPEAKING_TASKS: tuple[SpeakingTask, ...] = (
    SpeakingTask(
        "intro_a1",
        "Introduce yourself: your name, where you are from, and what you do.",
        "A1",
        seconds_hint=30,
        keywords=("name", "from", "live"),
    ),
    SpeakingTask(
        "family_a1",
        "Talk about your family: who they are and what they do.",
        "A1",
        seconds_hint=30,
    ),
    SpeakingTask(
        "weekend_a2",
        "Describe what you did last weekend, and say why you liked it.",
        "A2",
        seconds_hint=45,
    ),
    SpeakingTask(
        "day_a2",
        "Describe your typical day from morning to evening.",
        "A2",
        seconds_hint=45,
    ),
    SpeakingTask(
        "food_a2",
        "Describe a meal you enjoyed: what it was, who you had it with, and why.",
        "A2",
        seconds_hint=45,
    ),
    SpeakingTask(
        "travel_b1",
        "Describe a trip you took. Explain where you went, who you went with, and what you learned.",
        "B1",
        seconds_hint=60,
    ),
    SpeakingTask(
        "opinion_b1",
        "Give your opinion on remote work. Give two reasons and one example.",
        "B1",
        seconds_hint=60,
    ),
    SpeakingTask(
        "problem_b2",
        "Describe a problem you solved at work or study. Say what caused it and what you did.",
        "B2",
        seconds_hint=75,
    ),
    SpeakingTask(
        "change_b2",
        "Describe one important change in your life in the last five years and its consequences.",
        "B2",
        seconds_hint=75,
    ),
)

_LEVEL_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")


def tasks_for_level(level: str | None) -> list[SpeakingTask]:
    """Tasks at the learner's level first, then easier ones. Never above the level."""
    if not level or level not in _LEVEL_ORDER:
        return [t for t in SPEAKING_TASKS if t.cefr_level in ("A1", "A2")]
    exact = [t for t in SPEAKING_TASKS if t.cefr_level == level]
    below = [t for t in SPEAKING_TASKS if t.cefr_level in _LEVEL_ORDER[: _LEVEL_ORDER.index(level)] and t.cefr_level != level]
    return exact + below


def task_view(t: SpeakingTask) -> dict:
    return {
        "task_id": t.id,
        "prompt": t.prompt,
        "cefr_level": t.cefr_level,
        "context_type": t.context_type,
        "seconds_hint": t.seconds_hint,
        "keywords": list(t.keywords),
    }


def get_task(task_id: str) -> SpeakingTask | None:
    for t in SPEAKING_TASKS:
        if t.id == task_id:
            return t
    return None
