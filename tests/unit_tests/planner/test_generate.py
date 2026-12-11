from dataclasses import replace
from datetime import date, timedelta
from typing import Any
from uuid import uuid4

from mealie.planner.engine import generate
from mealie.planner.engine.types import (
    AttendanceException,
    ConvenienceItem,
    EatOutRule,
    EngineSettings,
    PlanDay,
    RecipeCandidate,
)
from tests.unit_tests.planner.conftest import member, plan_input, recipe

MON = date(2026, 12, 7)
FRIDAY_TAKEOUT = EatOutRule("takeout", "FREQ=WEEKLY;BYDAY=FR", MON, None, "pizza")


def many(n: int, **kw: Any) -> tuple[RecipeCandidate, ...]:
    return tuple(recipe(name=f"R{i:02d}", **kw) for i in range(n))


def day(d: int) -> date:
    return date(2026, 12, d)


def kinds(inp: Any) -> list[str]:
    return [d.kind for d in generate(inp)]


def by_date(inp: Any) -> dict[date, PlanDay]:
    return {d.date: d for d in generate(inp)}


def test_friday_takeout_is_skipped_by_leftovers():
    inp = plan_input(MON, day(13), recipes=many(10, keeps_days=3), rules=(FRIDAY_TAKEOUT,))
    assert kinds(inp) == ["cook", "leftovers", "leftovers", "cook", "takeout", "leftovers", "cook"]


def test_friday_delivery_is_not_cooked_and_skipped_by_leftovers():
    rule = EatOutRule("delivery", "FREQ=WEEKLY;BYDAY=FR", MON, None, "pizza")
    inp = plan_input(MON, day(13), recipes=many(10, keeps_days=3), rules=(rule,))
    assert kinds(inp) == ["cook", "leftovers", "leftovers", "cook", "delivery", "leftovers", "cook"]


def test_shelf_life_counts_calendar_days_across_takeout():
    # Thu cook, Fri takeout, Sat is 2 days later and the recipe keeps only 2 days
    inp = plan_input(day(10), day(12), recipes=many(10, keeps_days=2), rules=(FRIDAY_TAKEOUT,))
    assert by_date(inp)[day(12)].kind == "cook"


def test_nobody_home_week_stops_batching():
    m = member()
    away = AttendanceException(m.id, day(14), day(20), home=False)
    inp = plan_input(day(10), day(20), members=(m,), exceptions=(away,), recipes=many(10))
    days = by_date(inp)
    assert days[day(13)].kind == "cook"
    assert days[day(13)].recipe_scale == 0.25  # 1 portion / 4 servings, nothing to batch
    assert all(days[day(d)].kind == "nobody_home" for d in range(14, 21))


def test_partial_attendance_scales_portions():
    a, b = member(1.0), member(0.5)
    inp = plan_input(
        MON,
        MON + timedelta(days=1),
        members=(a, b),
        pattern={(b.id, 1): False},
        recipes=many(5, servings=2),
        settings=EngineSettings(max_batch_days=1),
    )
    days = generate(inp)
    assert (days[0].portions, days[0].recipe_scale) == (1.5, 0.75)
    assert (days[1].portions, days[1].recipe_scale) == (1.0, 0.5)


def test_lazy_day_prefers_leftovers_then_stock_then_buy():
    item = ConvenienceItem(uuid4(), "frozen pizza", feeds=2, stock=3)
    after_cook = plan_input(MON, day(8), recipes=many(5), overrides={day(8): "lazy"})
    assert by_date(after_cook)[day(8)].kind == "leftovers"

    with_stock = plan_input(MON, MON, recipes=many(5), overrides={MON: "lazy"}, convenience=(item,))
    lazy = generate(with_stock)[0]
    assert lazy.kind == "convenience" and lazy.convenience_units == 1
    assert lazy.convenience_item_id == item.id

    without_stock = replace(with_stock, convenience=())
    lazy = generate(without_stock)[0]
    assert lazy.kind == "convenience" and lazy.convenience_item_id is None


def test_convenience_units_round_up():
    item = ConvenienceItem(uuid4(), "frozen pizza", feeds=2, stock=5)
    inp = plan_input(
        MON,
        MON,
        members=(member(), member(), member()),
        overrides={MON: "lazy"},
        convenience=(item,),
    )
    assert generate(inp)[0].convenience_units == 2  # portions 3, feeds 2


def test_convenience_reserved_by_earlier_days_and_locked_days():
    item = ConvenienceItem(uuid4(), "frozen pizza", feeds=1, stock=1)
    locked = PlanDay(MON, "convenience", 1.0, convenience_item_id=item.id, convenience_units=1, locked=True)
    inp = plan_input(
        MON,
        day(8),
        overrides={day(8): "lazy"},
        convenience=(item,),
        locked={MON: locked},
    )
    second = by_date(inp)[day(8)]
    assert second.kind == "convenience" and second.convenience_item_id is None  # stock already reserved


def test_forced_cook_interrupts_leftovers():
    inp = plan_input(MON, day(9), recipes=many(10), overrides={day(8): "cook"})
    days = by_date(inp)
    assert days[day(8)].kind == "cook"
    assert days[MON].kind == "cook" and days[day(9)].kind == "leftovers"
    assert days[day(9)].cooked_on == day(8)


def test_span_shrinks_before_no_match():
    # keeps 2 days: a 3 day span is too long, 2 days is fine, then the only recipe is inside the variety window
    inp = plan_input(
        MON,
        day(9),
        recipes=many(1, keeps_days=2),
        settings=EngineSettings(max_batch_days=3, variety_window_days=14),
    )
    assert kinds(inp) == ["cook", "leftovers", "no_match"]


def test_no_candidate_gives_no_match_and_continues():
    # Monday allows no effort at all, Tuesday allows fast
    inp = plan_input(
        MON,
        day(8),
        recipes=many(1),
        settings=EngineSettings(
            max_batch_days=1,
            effort_by_weekday={0: frozenset(), 1: frozenset({"fast"})},
        ),
    )
    assert kinds(inp) == ["no_match", "cook"]


def test_locked_days_survive_and_locked_cook_rescales():
    locked_eat_out = PlanDay(day(8), "eat_out", 1.0, locked=True)
    locked_recipe = recipe(name="Locked", keeps_days=3, servings=4)
    locked_cook = PlanDay(day(10), "cook", 1.0, locked_recipe.id, recipe_scale=1.0, locked=True)
    inp = plan_input(
        MON,
        day(12),
        recipes=(locked_recipe, *many(10)),
        locked={day(8): locked_eat_out, day(10): locked_cook},
    )
    days = by_date(inp)
    assert days[day(8)] == locked_eat_out
    assert days[day(10)].recipe_id == locked_recipe.id and days[day(10)].locked
    assert days[day(10)].recipe_scale == 0.75  # Thu + Fri + Sat leftovers = 3 portions / 4 servings
    assert [days[day(d)].kind for d in (11, 12)] == ["leftovers", "leftovers"]
    assert days[day(10)].recipe_id not in {days[d].recipe_id for d in (MON, day(9))}


def test_locked_eat_out_is_skipped_by_leftovers():
    locked = PlanDay(day(8), "eat_out", 1.0, locked=True)
    days = by_date(plan_input(MON, day(9), recipes=many(10), locked={day(8): locked}))
    assert days[MON].kind == "cook"
    assert days[day(9)].kind == "leftovers" and days[day(9)].cooked_on == MON


def test_locked_convenience_day_ends_the_span():
    locked = PlanDay(day(8), "convenience", 1.0, locked=True)
    days = by_date(plan_input(MON, day(9), recipes=many(10), locked={day(8): locked}))
    assert days[day(9)].kind == "cook"


def test_locked_cook_day_counts_in_variety_history():
    only = recipe(name="Only")
    locked = PlanDay(day(10), "cook", 1.0, only.id, recipe_scale=1.0, locked=True)
    inp = plan_input(MON, day(10), recipes=(only,), locked={day(10): locked}, settings=EngineSettings(max_batch_days=1))
    assert kinds(inp)[0] == "no_match"


def test_scale_rounds_half_up():
    # 2.5 portions / 4 servings = 0.625 -> 0.75 (banker's rounding would give 0.5)
    inp = plan_input(MON, MON, members=(member(1.0), member(1.5)), recipes=many(1, servings=4))
    assert generate(inp)[0].recipe_scale == 0.75


def test_locked_cook_with_unknown_recipe_is_planned_normally():
    ghost = PlanDay(MON, "cook", 1.0, uuid4(), recipe_scale=1.0, locked=True)
    inp = plan_input(MON, MON, recipes=many(3), locked={MON: ghost})
    out = generate(inp)[0]
    assert out.kind == "cook" and out.recipe_id != ghost.recipe_id and not out.locked


def test_missing_servings_flags_and_scale_one():
    inp = plan_input(MON, MON, recipes=many(1, servings=0))
    d = generate(inp)[0]
    assert d.recipe_scale == 1.0 and "missing_servings" in d.flags


def test_variety_applies_within_one_run():
    inp = plan_input(MON, day(10), recipes=many(2), settings=EngineSettings(max_batch_days=1))
    assert kinds(inp) == ["cook", "cook", "no_match", "no_match"]


def test_last_made_is_inside_variety_window():
    r = recipe(name="Recent", last_made=MON - timedelta(days=3))
    inp = plan_input(MON, MON, recipes=(r,))
    assert kinds(inp) == ["no_match"]


SEED_A = 1
SEED_B = 2


def test_same_seed_same_plan_new_seed_differs():
    inp = plan_input(
        MON,
        day(12),
        recipes=many(8),
        seed=SEED_A,
        settings=EngineSettings(max_batch_days=1),
    )
    assert generate(inp) == generate(inp)
    names = {r.id: r.name for r in inp.recipes}
    seq_a = [names[d.recipe_id] for d in generate(inp)]
    seq_b = [names[d.recipe_id] for d in generate(replace(inp, seed=SEED_B))]
    assert seq_a != seq_b


def test_carried_leftovers_cover_their_days_unless_no_longer_food_days():
    m = member()
    cooked = uuid4()
    carry = {d: PlanDay(d, "leftovers", 1.0, cooked, cooked_on=MON) for d in (day(8), day(9))}
    away = AttendanceException(m.id, day(9), day(9), False)
    inp = plan_input(day(8), day(11), members=(m,), recipes=many(10), carry=carry, exceptions=(away,))
    out = by_date(inp)
    assert (out[day(8)].kind, out[day(8)].recipe_id, out[day(8)].cooked_on) == ("leftovers", cooked, MON)
    assert out[day(9)].kind == "nobody_home"
    assert out[day(10)].kind == "cook"
