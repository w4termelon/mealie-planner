import random
from datetime import date
from uuid import UUID

from .types import Dimension, Effort, Filters, PlanInput, RecipeCandidate

FAST_BELOW_SECONDS = 1800
ELABORATE_ABOVE_SECONDS = 3600
PICK_POOL = 5


def effort_of(r: RecipeCandidate) -> Effort:
    if r.effort_override:
        return r.effort_override
    seconds = r.total_time_seconds if r.total_time_seconds is not None else r.prep_time_seconds
    if seconds is None:
        return "normal"
    if seconds < FAST_BELOW_SECONDS:
        return "fast"
    return "elaborate" if seconds > ELABORATE_ABOVE_SECONDS else "normal"


def matches_filters(r: RecipeCandidate, f: Filters | None, tag_dimension: dict[UUID, Dimension]) -> bool:
    """OR within a dimension, AND across dimensions, efforts and favorites."""
    if f is None:
        return True
    if any(not (r.tag_ids & tags) for tags in f.tags.values() if tags):
        return False
    if f.efforts and effort_of(r) not in f.efforts:
        return False
    return not f.favorites_of or bool(r.favorited_by & f.favorites_of)


def eligible(
    r: RecipeCandidate,
    cook_day: date,
    span: list[date],
    people: frozenset[UUID],
    inp: PlanInput,
    history: dict[UUID, list[date]],
    tag_dimension: dict[UUID, Dimension],
) -> bool:
    if not matches_filters(r, inp.filters, tag_dimension):
        return False
    allowed = inp.settings.effort_by_weekday.get(cook_day.weekday())
    if allowed is not None and effort_of(r) not in allowed:
        return False
    if any(level == "never" and tag in r.tag_ids for m in people for tag, level in inp.preferences.get(m, {}).items()):
        return False
    extra_days = (span[-1] - cook_day).days
    if extra_days > 0 and not (r.batch_friendly and r.keeps_days > extra_days):
        return False
    return all(abs((cook_day - d).days) >= inp.settings.variety_window_days for d in history.get(r.id, []))


_PREF_POINTS = {"love": 2, "like": 1, "dislike": -2}


def score(r: RecipeCandidate, day: date, people: frozenset[UUID], inp: PlanInput) -> float:
    total = 0.0
    home = [m for m in inp.members if m.id in people]
    if r.favorited_by & {m.user_id for m in home if m.user_id}:
        total += 3
    total += 0.5 * (r.rating or 0)
    for m in home:
        prefs = inp.preferences.get(m.id, {})
        total += sum(_PREF_POINTS.get(prefs.get(t, ""), 0) for t in r.tag_ids)
    period = next((p for p in inp.moods if p.date_from <= day <= p.date_to), None)
    if period:
        if period.ai_ranking is not None:
            if r.id in period.ai_ranking:
                total += 3 * (1 - period.ai_ranking.index(r.id) / len(period.ai_ranking))
        elif r.tag_ids & period.mood_tag_ids:
            total += 3
    total += 1 if r.last_made is None else min((day - r.last_made).days / 30, 1)
    return total


def pick(scored: list[tuple[float, RecipeCandidate]], rng: random.Random) -> RecipeCandidate:
    top = sorted(scored, key=lambda s: (-s[0], s[1].name))[:PICK_POOL]
    floor = top[-1][0]
    return rng.choices([r for _, r in top], weights=[s - floor + 1 for s, _ in top])[0]
