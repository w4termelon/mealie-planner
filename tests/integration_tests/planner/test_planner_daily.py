from datetime import date

import pytest
from sqlalchemy.orm import Session

from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import (
    PlanDaySave,
    PlannerConvenienceItemSave,
    PlannerHouseholdSettingsSave,
    PlannerMemberSave,
)
from mealie.planner.services.daily import planner_daily
from mealie.schema.household.group_shopping_list import ShoppingListSave
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


@pytest.fixture
def user(unique_user_fn_scoped: TestUser) -> TestUser:
    return unique_user_fn_scoped


def _repos(session: Session, user: TestUser) -> PlannerRepos:
    return PlannerRepos(session, user._group_id, user._household_id)


def _setup(session: Session, user: TestUser, stock=3, min_stock=2, brand="", list_id=None):
    scope = {"group_id": user._group_id, "household_id": user._household_id}
    repos = _repos(session, user)
    repos.settings.create(PlannerHouseholdSettingsSave(shopping_list_id=list_id, **scope))
    return repos.convenience.create(
        PlannerConvenienceItemSave(name="Pizza", brand=brand, stock=stock, min_stock=min_stock, **scope)
    )


def _day(session: Session, user: TestUser, item, day: date, units=1):
    return _repos(session, user).plan_days.create(
        PlanDaySave(
            date=day,
            kind="convenience",
            convenience_item_id=item.id,
            convenience_units=units,
            group_id=user._group_id,
            household_id=user._household_id,
        )
    )


def _list(user: TestUser):
    return user.repos.group_shopping_lists.create(
        ShoppingListSave(name=random_string(), group_id=user._group_id, user_id=user.user_id)
    )


def _items(user: TestUser, shopping_list):
    return user.repos.group_shopping_lists.get_one(shopping_list.id).list_items  # type: ignore[union-attr]


def _stock(session: Session, user: TestUser, item) -> int:
    session.expire_all()
    return _repos(session, user).convenience.get_one(item.id).stock  # type: ignore[union-attr]


def test_consumes_past_convenience_days_once(session: Session, user: TestUser):
    item = _setup(session, user, stock=3, min_stock=0)
    _day(session, user, item, date(2026, 12, 9))
    planner_daily(date(2026, 12, 10))
    planner_daily(date(2026, 12, 10))
    assert _stock(session, user, item) == 2


def test_consumption_floors_at_zero(session: Session, user: TestUser):
    item = _setup(session, user, stock=1, min_stock=0)
    _day(session, user, item, date(2026, 12, 9), units=5)
    planner_daily(date(2026, 12, 10))
    assert _stock(session, user, item) == 0


def test_low_stock_added_once_to_shopping_list(session: Session, user: TestUser):
    shopping_list = _list(user)
    item = _setup(session, user, stock=3, min_stock=2, brand="Dr. Oetker", list_id=shopping_list.id)
    _day(session, user, item, date(2026, 12, 9), units=1)  # stock 2 after consumption
    _day(session, user, item, date(2026, 12, 11), units=1)  # reserved: 2 - 1 = 1 < 2

    planner_daily(date(2026, 12, 10))
    planner_daily(date(2026, 12, 10))

    items = _items(user, shopping_list)
    assert [(i.note, i.quantity) for i in items] == [("Pizza (Dr. Oetker)", 1)]


def test_no_shopping_list_is_skipped(session: Session, user: TestUser):
    item = _setup(session, user, stock=0, min_stock=2)
    planner_daily(date(2026, 12, 10))
    assert _stock(session, user, item) == 0


def test_falls_back_to_first_list_when_setting_is_null(session: Session, user: TestUser):
    first = _list(user)
    _list(user)
    _setup(session, user, stock=0, min_stock=2)
    planner_daily(date(2026, 12, 10))
    assert [(i.note, i.quantity) for i in _items(user, first)] == [("Pizza", 2)]


def test_one_failing_household_does_not_stop_others(session: Session, user: TestUser, monkeypatch):
    from mealie.planner.services import daily

    shopping_list = _list(user)
    _setup(session, user, stock=0, min_stock=1, list_id=shopping_list.id)

    real = daily._consume_past_days
    calls = []

    def boom(s, household_id, today):
        calls.append(household_id)
        if len(calls) == 1:
            raise RuntimeError("bad household")
        real(s, household_id, today)

    monkeypatch.setattr(daily, "_consume_past_days", boom)
    planner_daily(date(2026, 12, 10))  # must not raise
    assert len(calls) >= 1


def test_household_with_members_but_no_settings_row(session: Session, user: TestUser):
    scope = {"group_id": user._group_id, "household_id": user._household_id}
    repos = _repos(session, user)
    repos.members.create(PlannerMemberSave(name="Anna", **scope))
    item = repos.convenience.create(PlannerConvenienceItemSave(name="Pizza", stock=3, min_stock=3, **scope))
    shopping_list = _list(user)
    _day(session, user, item, date(2026, 12, 9))

    planner_daily(date(2026, 12, 10))

    assert _stock(session, user, item) == 2
    assert [(i.note, i.quantity) for i in _items(user, shopping_list)] == [("Pizza", 1)]
