from datetime import date

from mealie.planner.engine.classify import classify_day, portions_on, rule_dates
from mealie.planner.engine.types import AttendanceException, EatOutRule

from .conftest import member, plan_input


def test_last_wednesday_rule_handles_four_and_five_wednesday_months():
    rule = EatOutRule("eat_out", "FREQ=MONTHLY;BYDAY=-1WE", date(2026, 11, 1), None, "")
    assert rule_dates(rule, date(2026, 11, 1), date(2026, 12, 31)) == {date(2026, 11, 25), date(2026, 12, 30)}


def test_every_friday_rule_respects_end_date():
    rule = EatOutRule("takeout", "FREQ=WEEKLY;BYDAY=FR", date(2026, 12, 1), date(2026, 12, 20), "")
    assert rule_dates(rule, date(2026, 12, 1), date(2026, 12, 31)) == {
        date(2026, 12, 4),
        date(2026, 12, 11),
        date(2026, 12, 18),
    }


def test_portions_sum_factors_of_members_home():
    a, b = member(1.0), member(0.5)
    inp = plan_input(date(2026, 12, 7), date(2026, 12, 8), members=(a, b), pattern={(b.id, 1): False})
    assert portions_on(date(2026, 12, 7), inp) == 1.5
    assert portions_on(date(2026, 12, 8), inp) == 1.0


def test_most_recent_exception_wins_on_overlap():
    a = member()
    inp = plan_input(
        date(2026, 12, 1),
        date(2026, 12, 31),
        members=(a,),
        exceptions=(
            AttendanceException(a.id, date(2026, 12, 1), date(2026, 12, 31), home=False),
            AttendanceException(a.id, date(2026, 12, 10), date(2026, 12, 10), home=True),
        ),
    )
    assert portions_on(date(2026, 12, 10), inp) == 1.0
    assert portions_on(date(2026, 12, 11), inp) == 0.0


def test_classification_precedence():
    a = member()
    monday, tuesday, friday = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 11)
    inp = plan_input(
        monday,
        friday,
        members=(a,),
        pattern={(a.id, 1): False},  # away on Tuesdays
        overrides={tuesday: "lazy", friday: "cook"},
    )
    hits = {friday: "takeout", tuesday: "eat_out"}
    assert classify_day(tuesday, inp, hits) == "nobody_home"
    assert classify_day(friday, inp, {friday: "takeout"}) == "cook"

    no_override = plan_input(monday, friday, members=(a,))
    assert classify_day(friday, no_override, {friday: "takeout"}) == "takeout"
    assert classify_day(monday, no_override, {}) == "normal"


def test_zero_portion_member_home_is_nobody_home():
    day = date(2026, 12, 7)
    inp = plan_input(day, day, members=(member(0.0),))
    assert classify_day(day, inp, {}) == "nobody_home"
