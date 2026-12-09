import random
from datetime import date
from uuid import uuid4

import pytest

from mealie.planner.engine.recipes import effort_of, eligible, matches_filters, pick, score
from mealie.planner.engine.types import EngineSettings, Filters, MoodPeriod

from .conftest import member, plan_input, recipe

MON = date(2026, 12, 7)
SAT = date(2026, 12, 12)


@pytest.mark.parametrize(
    "total,expected", [(1799, "fast"), (1800, "normal"), (3600, "normal"), (3601, "elaborate"), (None, "normal")]
)
def test_effort_thresholds(total, expected):
    assert effort_of(recipe(total_time_seconds=total, prep_time_seconds=None)) == expected


def test_effort_falls_back_to_prep_time():
    assert effort_of(recipe(total_time_seconds=None, prep_time_seconds=600)) == "fast"


def test_effort_override_wins():
    assert effort_of(recipe(total_time_seconds=7200, effort_override="fast")) == "fast"


def test_filters_or_within_dimension_and_across():
    korean, japanese, german = uuid4(), uuid4(), uuid4()
    spicy, mild = uuid4(), uuid4()
    dims = {korean: "cuisine", japanese: "cuisine", german: "cuisine", spicy: "flavor", mild: "flavor"}
    f = Filters(tags={"cuisine": frozenset({korean, japanese}), "flavor": frozenset({spicy})})
    assert matches_filters(recipe(tag_ids=frozenset({korean, spicy})), f, dims)
    assert matches_filters(recipe(tag_ids=frozenset({japanese, spicy})), f, dims)
    assert not matches_filters(recipe(tag_ids=frozenset({korean, mild})), f, dims)
    assert not matches_filters(recipe(tag_ids=frozenset({german, spicy})), f, dims)
    assert matches_filters(recipe(), None, dims)


def test_filters_effort_and_favorites():
    u = uuid4()
    f = Filters(efforts=frozenset({"fast"}), favorites_of=frozenset({u}))
    assert matches_filters(recipe(favorited_by=frozenset({u})), f, {})
    assert not matches_filters(recipe(), f, {})
    assert not matches_filters(recipe(total_time_seconds=7200, favorited_by=frozenset({u})), f, {})


def test_never_tag_excludes_only_when_member_home():
    a, b = member(), member()
    spicy = uuid4()
    r = recipe(tag_ids=frozenset({spicy}))
    inp = plan_input(MON, MON, members=(a, b), preferences={b.id: {spicy: "never"}})
    assert not eligible(r, MON, [MON], frozenset({a.id, b.id}), inp, {}, {})
    assert eligible(r, MON, [MON], frozenset({a.id}), inp, {}, {})


def test_variety_window_uses_history_both_directions():
    r = recipe()
    inp = plan_input(MON, MON)
    people = frozenset({inp.members[0].id})
    h = {r.id: [date(2026, 12, 7)]}
    assert not eligible(r, date(2026, 12, 20), [date(2026, 12, 20)], people, inp, h, {})  # 13 days
    assert eligible(r, date(2026, 12, 21), [date(2026, 12, 21)], people, inp, h, {})  # 14 days
    assert not eligible(r, date(2026, 11, 25), [date(2026, 11, 25)], people, inp, h, {})  # 12 days before


def test_keeps_days_and_batch_friendly_limit_span():
    inp = plan_input(MON, MON)
    people = frozenset({inp.members[0].id})
    span3 = [date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)]
    assert not eligible(recipe(keeps_days=2), span3[0], span3, people, inp, {}, {})
    assert not eligible(recipe(batch_friendly=False), span3[0], span3, people, inp, {}, {})
    assert eligible(recipe(keeps_days=3), span3[0], span3, people, inp, {}, {})


def test_effort_by_weekday():
    inp = plan_input(MON, MON, settings=EngineSettings())
    people = frozenset({inp.members[0].id})
    slow = recipe(total_time_seconds=5400)
    assert not eligible(slow, MON, [MON], people, inp, {}, {})
    assert eligible(slow, SAT, [SAT], people, inp, {}, {})


def test_filters_applied_in_eligible():
    u = uuid4()
    inp = plan_input(MON, MON, filters=Filters(favorites_of=frozenset({u})))
    people = frozenset({inp.members[0].id})
    assert not eligible(recipe(), MON, [MON], people, inp, {}, {})
    assert eligible(recipe(favorited_by=frozenset({u})), MON, [MON], people, inp, {}, {})


def test_score_adds_spec_points():
    user = uuid4()
    a = member(user_id=user)
    loved = uuid4()
    r = recipe(favorited_by=frozenset({user}), rating=4, tag_ids=frozenset({loved}))
    inp = plan_input(MON, MON, members=(a,), preferences={a.id: {loved: "love"}})
    assert score(r, MON, frozenset({a.id}), inp) == 3 + 2.0 + 2 + 1


def test_score_like_dislike_and_recency():
    a = member()
    t1, t2 = uuid4(), uuid4()
    inp = plan_input(MON, MON, members=(a,), preferences={a.id: {t1: "like", t2: "dislike"}})
    r = recipe(tag_ids=frozenset({t1, t2}), last_made=date(2026, 11, 22))  # 15 days
    assert score(r, MON, frozenset({a.id}), inp) == 1 - 2 + 0.5


def test_mood_match_and_ai_ranking_replace():
    mood = uuid4()
    r1 = recipe(tag_ids=frozenset({mood}), last_made=MON)
    r2 = recipe(last_made=MON)
    a = member()
    people = frozenset({a.id})
    period = MoodPeriod(MON, MON, frozenset({mood}), None)
    inp = plan_input(MON, MON, members=(a,), moods=(period,))
    assert score(r1, MON, people, inp) == 3
    assert score(r2, MON, people, inp) == 0
    ranked = MoodPeriod(MON, MON, frozenset({mood}), (r2.id, r1.id))
    inp = plan_input(MON, MON, members=(a,), moods=(ranked,))
    assert score(r2, MON, people, inp) == 3
    assert score(r1, MON, people, inp) == 1.5
    assert score(r2, MON, people, inp) > score(r1, MON, people, inp)
    assert score(recipe(last_made=MON), MON, people, inp) == 0


def test_pick_is_deterministic_for_a_seed():
    scored = [(float(i), recipe(name=f"r{i}")) for i in range(8)]
    assert pick(scored, random.Random(7)).id == pick(scored, random.Random(7)).id
    assert pick(scored, random.Random(7)).id == pick(list(reversed(scored)), random.Random(7)).id


def test_pick_only_from_top_five():
    scored = [(float(i), recipe(name=f"r{i}")) for i in range(10)]
    top = {r.id for s, r in scored if s >= 5}
    for seed in range(30):
        assert pick(scored, random.Random(seed)).id in top
