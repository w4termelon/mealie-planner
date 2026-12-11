from types import SimpleNamespace

from mealie.planner.services.plan_service import _is_planner_title


def test_old_german_takeout_title_is_still_the_planners():
    row = SimpleNamespace(kind="takeout", convenience_item_id=None)
    assert _is_planner_title(row, "Essen bestellen: Pizza", {})
    assert _is_planner_title(row, "Essen zum Mitnehmen: Pizza", {})
    assert not _is_planner_title(row, "Pizza bei Oma", {})


def test_delivery_title_is_the_planners():
    row = SimpleNamespace(kind="delivery", convenience_item_id=None)
    assert _is_planner_title(row, "Delivery: Pizza", {})
    assert _is_planner_title(row, "Essen bestellen", {})
