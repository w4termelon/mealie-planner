import math
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from random import Random
from uuid import UUID

from .classify import classify_day, members_home, portions_on, rule_dates
from .recipes import eligible, pick, score
from .types import DayClass, PlanDay, PlanInput, RecipeCandidate

_NOT_FOOD: frozenset[DayClass] = frozenset({"nobody_home", "eat_out", "takeout"})
_SCALE_STEP = 0.25


def _scale(total_portions: float, servings: float) -> float:
    return max(round(total_portions / servings / _SCALE_STEP) * _SCALE_STEP, _SCALE_STEP)


def _choose(
    day: date, span: list[date], inp: PlanInput, history: dict[UUID, list[date]], rng: Random
) -> RecipeCandidate | None:
    """Pick a recipe for the longest span (shrinking from the end) that has any eligible candidate."""
    while span:
        people = frozenset(m.id for d in span for m in members_home(d, inp))
        cands = [r for r in inp.recipes if eligible(r, day, span, people, inp, history, inp.tag_dimension)]
        if cands:
            return pick([(score(r, day, people, inp), r) for r in cands], rng)
        span.pop()
    return None


def _convenience_day(day: date, portions: float, inp: PlanInput, reserved: dict[UUID, int]) -> PlanDay:
    out = PlanDay(day, "convenience", portions)
    fits = [
        (item, units)
        for item in inp.convenience
        if item.stock - reserved[item.id] >= (units := math.ceil(portions / item.feeds))
    ]
    if fits:
        item, units = min(fits, key=lambda f: (-(f[0].stock - reserved[f[0].id]), f[0].name))
        reserved[item.id] += units
        out.convenience_item_id, out.convenience_units = item.id, units
    return out


def _build_span(
    day: date, dates: list[date], cls: dict[date, DayClass], locked: dict[date, PlanDay], max_batch_days: int
) -> list[date]:
    span = [day]
    for d in dates[dates.index(day) + 1 :]:
        if len(span) >= max_batch_days:
            break
        if d in locked or cls[d] == "cook":
            break  # ponytail: any locked day ends the batch, even a locked eat-out
        if cls[d] in _NOT_FOOD:
            continue
        span.append(d)
    return span


def generate(inp: PlanInput) -> list[PlanDay]:
    rng = Random(inp.seed)
    recipes = {r.id: r for r in inp.recipes}
    # a locked cook day whose recipe is unknown is planned normally
    locked = {d: p for d, p in inp.locked.items() if p.kind != "cook" or p.recipe_id in recipes}

    history: dict[UUID, list[date]] = defaultdict(list, {k: list(v) for k, v in inp.history.items()})
    for r in inp.recipes:
        if r.last_made is not None:
            history[r.id].append(r.last_made)
    for d, p in locked.items():
        if p.kind == "cook" and p.recipe_id:
            history[p.recipe_id].append(d)

    rule_hits = {}
    for rule in inp.rules:  # later rule wins on clash
        rule_hits.update(dict.fromkeys(rule_dates(rule, inp.start, inp.end), rule.kind))

    reserved: dict[UUID, int] = defaultdict(int)
    for p in locked.values():
        if p.kind == "convenience" and p.convenience_item_id:
            reserved[p.convenience_item_id] += p.convenience_units

    dates = [inp.start + timedelta(days=i) for i in range((inp.end - inp.start).days + 1)]
    cls = {d: classify_day(d, inp, rule_hits) for d in dates}

    covered: dict[date, PlanDay] = {}
    out: list[PlanDay] = []
    for day in dates:
        portions = portions_on(day, inp)
        is_locked = day in locked
        if is_locked and locked[day].kind != "cook":
            out.append(replace(locked[day]))
            continue
        if not is_locked:
            if cls[day] in _NOT_FOOD:
                out.append(PlanDay(day, cls[day], portions))  # type: ignore[arg-type]  # same literals as DayKind
                continue
            if day in covered and cls[day] != "cook":
                out.append(covered[day])
                continue
            if cls[day] == "lazy":
                out.append(_convenience_day(day, portions, inp, reserved))
                continue

        span = _build_span(day, dates, cls, locked, inp.settings.max_batch_days)
        if is_locked:
            recipe = recipes[locked[day].recipe_id]  # type: ignore[index]  # filtered above
            while len(span) > 1 and not ((span[-1] - day).days < recipe.keeps_days and recipe.batch_friendly):
                span.pop()
        else:
            chosen = _choose(day, span, inp, history, rng)
            if chosen is None:
                out.append(PlanDay(day, "no_match", portions))
                continue
            recipe = chosen

        flags: frozenset[str] = frozenset()
        scale = 1.0
        if recipe.servings > 0:
            scale = _scale(sum(portions_on(d, inp) for d in span), recipe.servings)
        else:
            flags = frozenset({"missing_servings"})
        out.append(PlanDay(day, "cook", portions, recipe.id, recipe_scale=scale, locked=is_locked, flags=flags))
        for d in span[1:]:
            covered[d] = PlanDay(d, "leftovers", portions_on(d, inp), recipe.id, cooked_on=day)
        if not is_locked:
            history[recipe.id].append(day)
    return out
