from datetime import date, datetime, time
from typing import Literal

from dateutil.rrule import rrulestr

from .types import DayClass, EatOutRule, Member, PlanInput


def _is_home(member: Member, day: date, inp: PlanInput) -> bool:
    home = inp.pattern.get((member.id, day.weekday()), True)
    # exceptions are in creation order: the last matching one wins
    for exc in inp.exceptions:
        if exc.member_id == member.id and exc.date_from <= day <= exc.date_to:
            home = exc.home
    return home


def members_home(day: date, inp: PlanInput) -> tuple[Member, ...]:
    return tuple(m for m in inp.members if _is_home(m, day, inp))


def portions_on(day: date, inp: PlanInput) -> float:
    return sum(m.portion_factor for m in members_home(day, inp))


def rule_dates(rule: EatOutRule, start: date, end: date) -> set[date]:
    rr = rrulestr(rule.rrule, dtstart=rule.start_date)  # date dtstart yields datetimes at 00:00
    last = min(end, rule.end_date) if rule.end_date else end
    return {d.date() for d in rr.between(datetime.combine(start, time.min), datetime.combine(last, time.min), inc=True)}


def classify_day(day: date, inp: PlanInput, rule_hits: dict[date, Literal["eat_out", "takeout"]]) -> DayClass:
    """nobody home > per-day override > recurring rule > normal."""
    if portions_on(day, inp) == 0:
        return "nobody_home"
    if day in inp.overrides:
        return inp.overrides[day]
    if day in rule_hits:
        return rule_hits[day]
    return "normal"
