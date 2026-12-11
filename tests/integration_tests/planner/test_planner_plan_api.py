from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from mealie.db.models.household import GroupMealPlan
from mealie.planner.routes import controller_config
from mealie.planner.services import plan_service
from mealie.schema.recipe.recipe import RecipeDraft
from mealie.schema.recipe.recipe_organizers import TagOut, TagSave
from tests.utils import api_routes
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser

HH = "/api/households/smart-planner"
PLAN = f"{HH}/plan"
WEEK = {"from": "2026-12-07", "to": "2026-12-13"}  # Monday to Sunday


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(controller_config, "planner_today", lambda: date(2026, 12, 1))
    monkeypatch.setattr(plan_service, "planner_today", lambda: date(2026, 12, 1))


def _accounts_off(api_client: TestClient, user: TestUser) -> None:
    """Switches off the members the planner adds for the household's accounts, so a test sets up its own."""
    for m in api_client.get(f"{HH}/members", headers=user.token).json():
        if m["userId"] and m["active"]:
            resp = api_client.put(f"{HH}/members/{m['id']}", json=m | {"active": False}, headers=user.token)
            assert resp.status_code == 200


@pytest.fixture
def user(api_client: TestClient, unique_user_fn_scoped: TestUser) -> TestUser:
    """A fresh group and household per test: plans, members and recipes don't leak between tests."""
    _accounts_off(api_client, unique_user_fn_scoped)
    return unique_user_fn_scoped


def _member(api_client: TestClient, user: TestUser, **data) -> dict:
    resp = api_client.post(f"{HH}/members", json={"name": random_string()} | data, headers=user.token)
    assert resp.status_code == 201
    return resp.json()


def _tag(user: TestUser) -> TagOut:
    return user.repos.tags.create(TagSave(name=random_string(), group_id=user._group_id))


def _recipe(user: TestUser, tags: list[TagOut] | None = None, name: str | None = None):
    return user.repos.recipes.create(
        RecipeDraft(
            name=name or random_string(),
            user_id=user.user_id,
            group_id=user._group_id,
            recipe_servings=2,
            tags=tags or [],
        )
    )


def _setup(api_client: TestClient, user: TestUser, members: int = 1, recipes: int = 6) -> list[dict]:
    for _ in range(recipes):
        _recipe(user)
    return [_member(api_client, user) for _ in range(members)]


def _generate(api_client: TestClient, user: TestUser, **body):
    return api_client.post(f"{PLAN}/generate", json=WEEK | body, headers=user.token)


def _plan(api_client: TestClient, user: TestUser, start: str = WEEK["from"], end: str = WEEK["to"]) -> dict[str, dict]:
    resp = api_client.get(f"{PLAN}?from={start}&to={end}", headers=user.token)
    assert resp.status_code == 200
    return {d["date"]: d for d in resp.json()}


def _meals(api_client: TestClient, user: TestUser, start: str = WEEK["from"], end: str = WEEK["to"]) -> list[dict]:
    url = f"{api_routes.households_mealplans}?start_date={start}&end_date={end}&perPage=-1"
    resp = api_client.get(url, headers=user.token)
    assert resp.status_code == 200
    return resp.json()["items"]


def _meal_on(api_client: TestClient, user: TestUser, day: str) -> dict:
    return next(e for e in _meals(api_client, user) if e["date"] == day)


def test_generate_writes_plan_and_mealie_entries(api_client: TestClient, user: TestUser):
    _setup(api_client, user, members=2)
    rule = {"kind": "takeout", "rrule": "FREQ=WEEKLY;BYDAY=FR", "startDate": "2026-12-01"}
    assert api_client.post(f"{HH}/rules", json=rule, headers=user.token).status_code == 201

    resp = _generate(api_client, user)
    assert resp.status_code == 200
    days = resp.json()
    assert [d["kind"] for d in days] == ["cook", "leftovers", "leftovers", "cook", "takeout", "leftovers", "cook"]
    assert all(d["portions"] == 2 for d in days)
    cook = days[0]
    assert cook["recipe"]["id"] == cook["recipeId"] and cook["recipeScale"] == 3.0  # 6 portions / 2 servings

    entries = _meals(api_client, user)
    assert len(entries) == 7
    assert {e["title"] for e in entries if e["recipeId"] is None} >= {"Takeout"}
    assert all(e["entryType"] == "dinner" for e in entries)
    leftovers = next(e for e in entries if e["date"] == "2026-12-08")
    assert leftovers["recipeId"] is None  # leftovers: no recipe link
    assert leftovers["title"] == f"Leftovers: {cook['recipe']['name']}"
    monday = next(e for e in entries if e["date"] == "2026-12-07")
    assert monday["recipeId"] == cook["recipeId"] and monday["recipeScale"] == 3.0
    assert monday["id"] == cook["mealplanEntryId"]
    assert all(e["userId"] == str(user.user_id) for e in entries)


def test_nobody_home_writes_no_entry(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    away = {"memberId": member["id"], "dateFrom": "2026-12-09", "dateTo": "2026-12-09"}
    assert api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token).status_code == 201

    assert _generate(api_client, user).status_code == 200
    day = _plan(api_client, user)["2026-12-09"]
    assert day["kind"] == "nobody_home" and day["mealplanEntryId"] is None
    assert [e for e in _meals(api_client, user) if e["date"] == "2026-12-09"] == []


def test_regenerate_keeps_locked_day(api_client: TestClient, user: TestUser):
    _setup(api_client, user, recipes=12)
    first = _generate(api_client, user, seed=1).json()[0]
    resp = api_client.patch(f"{PLAN}/2026-12-07", json={"locked": True}, headers=user.token)
    assert resp.status_code == 200 and resp.json()["locked"] is True

    resp = api_client.post(f"{PLAN}/shuffle", json=WEEK, headers=user.token)
    assert resp.status_code == 200
    again = resp.json()[0]
    assert (again["recipeId"], again["locked"], again["mealplanEntryId"]) == (
        first["recipeId"],
        True,
        first["mealplanEntryId"],
    )
    assert len(_meals(api_client, user)) == 7


def test_same_seed_gives_same_plan(api_client: TestClient, user: TestUser):
    _setup(api_client, user, recipes=12)
    first = [d["recipeId"] for d in _generate(api_client, user, seed=7).json()]
    assert [d["recipeId"] for d in _generate(api_client, user, seed=7).json()] == first


def test_edit_in_mealie_planner_locks_day(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    _generate(api_client, user)
    new_recipe = _recipe(user)  # created after generating, so the plan cannot use it
    entry = _meal_on(api_client, user, "2026-12-07")
    assert entry["recipeId"] != str(new_recipe.id)

    body = entry | {"recipeId": str(new_recipe.id)}
    resp = api_client.put(api_routes.households_mealplans_item_id(entry["id"]), json=body, headers=user.token)
    assert resp.status_code == 200

    assert _generate(api_client, user).status_code == 200
    day = _plan(api_client, user)["2026-12-07"]
    assert day["locked"] is True and day["recipeId"] == str(new_recipe.id)
    assert (day["kind"], day["source"], day["mealplanEntryId"]) == ("cook", "manual", entry["id"])


def test_edited_title_in_mealie_locks_day(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    _generate(api_client, user)
    entry = _meal_on(api_client, user, "2026-12-08")
    body = entry | {"title": "Pizza with friends"}
    resp = api_client.put(api_routes.households_mealplans_item_id(entry["id"]), json=body, headers=user.token)
    assert resp.status_code == 200

    _generate(api_client, user)
    day = _plan(api_client, user)["2026-12-08"]
    assert (day["locked"], day["source"]) == (True, "manual")
    assert _meal_on(api_client, user, "2026-12-08")["title"] == "Pizza with friends"


def test_deleted_mealie_entry_is_not_recreated(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    _generate(api_client, user)
    entry = _meal_on(api_client, user, "2026-12-08")
    assert (
        api_client.delete(api_routes.households_mealplans_item_id(entry["id"]), headers=user.token).status_code == 200
    )

    assert _generate(api_client, user).status_code == 200
    day = _plan(api_client, user)["2026-12-08"]
    assert (day["locked"], day["source"], day["mealplanEntryId"]) == (True, "manual", None)
    assert [e for e in _meals(api_client, user) if e["date"] == "2026-12-08"] == []


def test_deleted_recipe_does_not_break_plan(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    cook = _generate(api_client, user).json()[0]
    slug = cook["recipe"]["slug"]
    assert api_client.delete(api_routes.recipes_slug(slug), headers=user.token).status_code == 200

    assert api_client.get(f"{PLAN}?from={WEEK['from']}&to={WEEK['to']}", headers=user.token).status_code == 200
    resp = _generate(api_client, user)
    assert resp.status_code == 200
    day = resp.json()[0]
    assert day["kind"] == "cook" and day["recipeId"] not in (None, cook["recipeId"])
    assert day["locked"] is False


def test_rule_label_change_retitles_unlocked_day(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    rule = {"kind": "takeout", "rrule": "FREQ=WEEKLY;BYDAY=FR", "startDate": "2026-12-01", "label": "Pizza"}
    rule_id = api_client.post(f"{HH}/rules", json=rule, headers=user.token).json()["id"]
    _generate(api_client, user)
    assert _meal_on(api_client, user, "2026-12-11")["title"] == "Takeout: Pizza"

    resp = api_client.put(f"{HH}/rules/{rule_id}", json=rule | {"label": "Sushi"}, headers=user.token)
    assert resp.status_code == 200
    assert _meal_on(api_client, user, "2026-12-11")["title"] == "Takeout: Sushi"
    assert _plan(api_client, user)["2026-12-11"]["locked"] is False


def test_delivery_rule_and_override(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    rule = {"kind": "delivery", "rrule": "FREQ=WEEKLY;BYDAY=FR", "startDate": "2026-12-01", "label": "Pizza"}
    assert api_client.post(f"{HH}/rules", json=rule, headers=user.token).status_code == 201
    _generate(api_client, user)
    assert _plan(api_client, user)["2026-12-11"]["kind"] == "delivery"
    assert _meal_on(api_client, user, "2026-12-11")["title"] == "Delivery: Pizza"

    resp = api_client.post(f"{HH}/overrides", json={"date": "2026-12-08", "kind": "delivery"}, headers=user.token)
    assert resp.status_code == 201
    assert _plan(api_client, user)["2026-12-08"]["kind"] == "delivery"


def test_attendance_change_recalculates(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    days = _generate(api_client, user).json()
    assert days[3]["date"] == "2026-12-10" and days[3]["kind"] == "cook"

    away = {"memberId": member["id"], "dateFrom": "2026-12-10", "dateTo": "2026-12-10"}
    assert api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token).status_code == 201

    plan = _plan(api_client, user)
    assert plan["2026-12-10"]["kind"] == "nobody_home"
    assert plan["2026-12-11"]["kind"] == "cook"
    assert plan["2026-12-07"]["mealplanEntryId"] == days[0]["mealplanEntryId"]  # before the change: untouched
    assert [e for e in _meals(api_client, user) if e["date"] == "2026-12-10"] == []


def test_config_change_without_plan_is_noop(api_client: TestClient, user: TestUser):
    _member(api_client, user)
    resp = api_client.post(f"{HH}/overrides", json={"date": "2026-12-08", "kind": "lazy"}, headers=user.token)
    assert resp.status_code == 201
    assert _plan(api_client, user) == {}


def test_range_validation(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    assert _generate(api_client, user, **{"from": "2026-12-10", "to": "2026-12-01"}).status_code == 422
    assert _generate(api_client, user, **{"from": "2026-12-01", "to": "2027-12-31"}).status_code == 422
    assert api_client.get(f"{PLAN}?from=2026-12-10&to=2026-12-01", headers=user.token).status_code == 422
    assert _generate(api_client, user, **{"from": "2026-01-01", "to": "2026-12-31"}).status_code == 200


def test_generate_without_members_is_422(api_client: TestClient, user: TestUser):
    _recipe(user)
    resp = _generate(api_client, user)
    assert resp.status_code == 422
    assert resp.json()["detail"]["message"] == "smart-planner.no-members"


def test_failed_write_rolls_back(api_client: TestClient, user: TestUser, monkeypatch):
    _setup(api_client, user, recipes=12)
    _generate(api_client, user)
    before_plan, before_meals = _plan(api_client, user), _meals(api_client, user)

    real_add = Session.add
    added = []

    def failing_add(self, instance, *args, **kwargs):
        if isinstance(instance, GroupMealPlan):
            added.append(instance)
            if len(added) == 3:
                raise RuntimeError("write failed")
        return real_add(self, instance, *args, **kwargs)

    monkeypatch.setattr(Session, "add", failing_add)
    with pytest.raises(RuntimeError):
        api_client.post(f"{PLAN}/shuffle", json=WEEK, headers=user.token)
    monkeypatch.setattr(Session, "add", real_add)

    assert _plan(api_client, user) == before_plan
    assert _meals(api_client, user) == before_meals


def test_patch_day_swaps_recipe_and_suggests(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    never = _tag(user)
    member = _member(api_client, user)
    prefs = [{"tagId": str(never.id), "level": "never"}]
    assert api_client.put(f"{HH}/members/{member['id']}/preferences", json=prefs, headers=user.token).status_code == 200
    banned = _recipe(user, tags=[never])
    _generate(api_client, user)

    resp = api_client.get(f"{PLAN}/2026-12-07/suggestions", headers=user.token)
    assert resp.status_code == 200
    suggested = [r["id"] for r in resp.json()]
    assert suggested and str(banned.id) not in suggested

    pick = suggested[0]
    resp = api_client.patch(f"{PLAN}/2026-12-07", json={"recipeId": pick, "note": "Birthday"}, headers=user.token)
    assert resp.status_code == 200
    day = resp.json()
    assert (day["kind"], day["recipeId"], day["locked"], day["source"], day["note"]) == (
        "cook",
        pick,
        True,
        "manual",
        "Birthday",
    )
    entry = _meal_on(api_client, user, "2026-12-07")
    assert (entry["recipeId"], entry["text"]) == (pick, "Birthday")
    assert _plan(api_client, user)["2026-12-08"]["recipeId"] == pick  # leftovers follow the new recipe

    assert api_client.patch(f"{PLAN}/2026-11-01", json={"locked": True}, headers=user.token).status_code == 404


def test_search_combines_filters(api_client: TestClient, user: TestUser):
    asian, german, spicy = _tag(user), _tag(user), _tag(user)
    dims = [
        {"tagId": str(asian.id), "dimension": "cuisine"},
        {"tagId": str(german.id), "dimension": "cuisine"},
        {"tagId": str(spicy.id), "dimension": "flavor"},
    ]
    assert api_client.put("/api/groups/smart-planner/tag-dimensions", json=dims, headers=user.token).status_code == 200
    r1 = _recipe(user, [asian, spicy], name="a " + random_string())
    r2 = _recipe(user, [german], name="b " + random_string())
    r3 = _recipe(user, [asian], name="c " + random_string())

    def search(query: str) -> list[str]:
        resp = api_client.get(f"{HH}/recipes/search?{query}", headers=user.token)
        assert resp.status_code == 200
        return [r["id"] for r in resp.json()]

    assert search(f"cuisine={asian.id}&cuisine={german.id}&flavor={spicy.id}") == [str(r1.id)]
    assert search(f"cuisine={asian.id}") == [str(r1.id), str(r3.id)]

    own = next(m for m in api_client.get(f"{HH}/members", headers=user.token).json() if m["userId"])
    resp = api_client.put(f"{HH}/members/{own['id']}", json=own | {"active": True}, headers=user.token)
    assert resp.status_code == 200
    url = api_routes.users_id_favorites_slug(user.user_id, r2.slug)
    assert api_client.post(url, headers=user.token).status_code == 200
    assert search("favoritesOnly=true") == [str(r2.id)]


def test_loader_tolerates_dangling_references(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    tag = _tag(user)
    prefs = [{"tagId": str(tag.id), "level": "never"}]
    api_client.put(f"{HH}/members/{member['id']}/preferences", json=prefs, headers=user.token)
    dims = [{"tagId": str(tag.id), "dimension": "mood"}]
    api_client.put("/api/groups/smart-planner/tag-dimensions", json=dims, headers=user.token)
    mood = {"dateFrom": "2026-12-07", "dateTo": "2026-12-13", "moodTagIds": [str(tag.id)]}
    api_client.post(f"{HH}/moods", json=mood, headers=user.token)
    item = api_client.post(f"{HH}/convenience", json={"name": "Pizza", "stock": 3}, headers=user.token).json()
    api_client.post(f"{HH}/overrides", json={"date": "2026-12-07", "kind": "lazy"}, headers=user.token)

    day = _generate(api_client, user).json()[0]
    assert (day["kind"], day["convenienceItemId"]) == ("convenience", item["id"])
    api_client.patch(f"{PLAN}/2026-12-07", json={"locked": True}, headers=user.token)

    assert api_client.delete(api_routes.organizers_tags_item_id(tag.id), headers=user.token).status_code == 200
    assert api_client.delete(f"{HH}/convenience/{item['id']}", headers=user.token).status_code == 200

    resp = _generate(api_client, user)
    assert resp.status_code == 200
    assert resp.json()[0]["kind"] == "convenience" and resp.json()[0]["locked"] is True


def test_plan_isolated_between_households(api_client: TestClient, unique_user: TestUser, h2_user: TestUser):
    _accounts_off(api_client, unique_user)
    _setup(api_client, unique_user)
    assert _generate(api_client, unique_user).status_code == 200

    assert _plan(api_client, h2_user) == {}
    assert _meals(api_client, h2_user) == []
    assert api_client.patch(f"{PLAN}/2026-12-07", json={"locked": True}, headers=h2_user.token).status_code == 404
    mine = _plan(api_client, unique_user)
    assert _generate(api_client, h2_user).status_code == 200  # h2's account is a member of its own household
    assert _plan(api_client, unique_user) == mine


def test_recalculation_never_plans_unstored_days(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    assert _generate(api_client, user, **{"from": "2026-12-20", "to": "2026-12-27"}).status_code == 200
    assert _generate(api_client, user).status_code == 200  # 12-07..12-13: a gap 12-14..12-19 remains

    resp = api_client.post(f"{HH}/overrides", json={"date": "2026-12-02", "kind": "lazy"}, headers=user.token)
    assert resp.status_code == 201  # recalculates from 12-02

    assert _plan(api_client, user, "2026-12-01", "2026-12-06") == {}
    assert _plan(api_client, user, "2026-12-14", "2026-12-19") == {}
    assert _meals(api_client, user, "2026-12-01", "2026-12-06") == []
    assert _meals(api_client, user, "2026-12-14", "2026-12-19") == []
    assert len(_plan(api_client, user, "2026-12-01", "2026-12-31")) == 15
    # leftovers stop at the end of each stored run
    assert _plan(api_client, user, "2026-12-20", "2026-12-20")["2026-12-20"]["kind"] == "cook"


def test_change_before_today_is_clamped(api_client: TestClient, user: TestUser, monkeypatch):
    (member,) = _setup(api_client, user)
    before = _generate(api_client, user).json()
    for module in (controller_config, plan_service):
        monkeypatch.setattr(module, "planner_today", lambda: date(2026, 12, 10))

    away = {"memberId": member["id"], "dateFrom": "2026-12-07", "dateTo": "2026-12-13"}
    assert api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token).status_code == 201

    plan = _plan(api_client, user)
    assert [plan[d["date"]]["mealplanEntryId"] for d in before[:3]] == [d["mealplanEntryId"] for d in before[:3]]
    assert {plan[d]["kind"] for d in ("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13")} == {"nobody_home"}


def test_recalculation_without_members_is_noop(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    _generate(api_client, user)
    before = _meals(api_client, user)
    assert api_client.delete(f"{HH}/members/{member['id']}", headers=user.token).status_code == 200
    assert _meals(api_client, user) == before


def test_failed_recalculation_never_fails_config_write(api_client: TestClient, user: TestUser, monkeypatch):
    _setup(api_client, user)
    _generate(api_client, user)

    def fail(_self, _day):
        raise RuntimeError("recalculation failed")

    monkeypatch.setattr(plan_service.PlanService, "recalculate_from", fail)
    resp = api_client.post(f"{HH}/overrides", json={"date": "2026-12-09", "kind": "lazy"}, headers=user.token)
    assert resp.status_code == 201
    assert [o["date"] for o in api_client.get(f"{HH}/overrides", headers=user.token).json()] == ["2026-12-09"]

    resp = api_client.patch(f"{PLAN}/2026-12-07", json={"locked": True}, headers=user.token)
    assert resp.status_code == 200
    resp = api_client.patch(f"{PLAN}/2026-12-07", json={"locked": False}, headers=user.token)
    assert resp.status_code == 200 and resp.json()["locked"] is False


def test_note_locks_day_and_survives_regenerate(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    _generate(api_client, user)
    resp = api_client.patch(f"{PLAN}/2026-12-08", json={"note": "Guests"}, headers=user.token)
    assert resp.status_code == 200
    assert (resp.json()["locked"], resp.json()["note"]) == (True, "Guests")

    _generate(api_client, user)
    assert _plan(api_client, user)["2026-12-08"]["note"] == "Guests"
    assert _meal_on(api_client, user, "2026-12-08")["text"] == "Guests"


def test_unlocking_drift_locked_day_replans_it(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    _generate(api_client, user)
    entry = _meal_on(api_client, user, "2026-12-08")
    body = entry | {"title": "Pizza with friends"}
    resp = api_client.put(api_routes.households_mealplans_item_id(entry["id"]), json=body, headers=user.token)
    assert resp.status_code == 200
    _generate(api_client, user)
    assert _plan(api_client, user)["2026-12-08"]["locked"] is True

    resp = api_client.patch(f"{PLAN}/2026-12-08", json={"locked": False}, headers=user.token)
    assert resp.status_code == 200
    day = resp.json()
    assert (day["locked"], day["source"]) == (False, "generated")
    replanned = _meal_on(api_client, user, "2026-12-08")
    assert replanned["title"].startswith("Leftovers: ")  # the whole batch is re-planned; SQLite may reuse the id

    _generate(api_client, user)
    assert _plan(api_client, user)["2026-12-08"]["locked"] is False


def test_entry_in_another_household_is_left_alone(
    api_client: TestClient, unique_user: TestUser, h2_user: TestUser, session: Session
):
    week = {"from": "2026-12-14", "to": "2026-12-20"}
    _accounts_off(api_client, unique_user)
    _setup(api_client, unique_user)
    assert _generate(api_client, unique_user, **week).status_code == 200
    entry = _meal_on_range(api_client, unique_user, "2026-12-15", week)
    locked_entry = _meal_on_range(api_client, unique_user, "2026-12-17", week)
    resp = api_client.patch(f"{PLAN}/2026-12-17", json={"locked": True}, headers=unique_user.token)
    assert resp.status_code == 200

    # the entry's household follows its user: as if the user had moved to household B
    moved = [entry["id"], locked_entry["id"]]
    session.execute(update(GroupMealPlan).where(GroupMealPlan.id.in_(moved)).values(user_id=h2_user.user_id))
    session.commit()

    assert _generate(api_client, unique_user, **week).status_code == 200
    plan = _plan(api_client, unique_user, week["from"], week["to"])
    assert (plan["2026-12-15"]["locked"], plan["2026-12-15"]["source"]) == (True, "manual")
    assert plan["2026-12-15"]["mealplanEntryId"] is None
    assert (plan["2026-12-17"]["locked"], plan["2026-12-17"]["mealplanEntryId"]) == (True, None)  # locked: detached too
    for before in (entry, locked_entry):
        theirs = _meal_on_range(api_client, h2_user, before["date"], week)
        assert (theirs["id"], theirs["title"], theirs["recipeId"]) == (
            before["id"],
            before["title"],
            before["recipeId"],
        )
    assert all(e["id"] not in moved for e in _meals(api_client, unique_user, week["from"], week["to"]))


def test_recalculation_replans_the_whole_batch(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    days = _generate(api_client, user).json()
    assert [d["kind"] for d in days[:3]] == ["cook", "leftovers", "leftovers"]
    assert days[0]["recipeScale"] == 1.5  # 3 portions / 2 servings

    other = next(r["id"] for r in api_client.get(f"{PLAN}/2026-12-09/suggestions", headers=user.token).json())
    resp = api_client.patch(f"{PLAN}/2026-12-09", json={"recipeId": other}, headers=user.token)
    assert resp.status_code == 200

    plan = _plan(api_client, user)
    assert (plan["2026-12-07"]["kind"], plan["2026-12-07"]["recipeScale"]) == ("cook", 1.0)  # now covers 2 days
    assert plan["2026-12-08"]["kind"] == "leftovers"
    assert _meal_on(api_client, user, "2026-12-07")["recipeScale"] == 1.0


def test_patch_recipe_and_note_on_day_without_entry(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    away = {"memberId": member["id"], "dateFrom": "2026-12-09", "dateTo": "2026-12-09"}
    api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token)
    _generate(api_client, user)
    recipe = _recipe(user)

    body = {"recipeId": str(recipe.id), "note": "Cooking for the neighbours"}
    resp = api_client.patch(f"{PLAN}/2026-12-09", json=body, headers=user.token)
    assert resp.status_code == 200
    day = resp.json()
    assert (day["kind"], day["recipeId"], day["note"], day["locked"]) == ("cook", str(recipe.id), body["note"], True)
    entry = _meal_on(api_client, user, "2026-12-09")
    assert (entry["recipeId"], entry["text"]) == (str(recipe.id), body["note"])


def test_recalculation_keeps_generation_boundaries(api_client: TestClient, user: TestUser):
    _setup(api_client, user, recipes=12)
    _generate(api_client, user, seed=1)
    _generate(api_client, user, seed=2, **{"from": "2026-12-14", "to": "2026-12-20"})

    resp = api_client.post(f"{HH}/overrides", json={"date": "2026-12-02", "kind": "lazy"}, headers=user.token)
    assert resp.status_code == 201

    plan = _plan(api_client, user, "2026-12-07", "2026-12-20")
    assert (plan["2026-12-13"]["kind"], plan["2026-12-13"]["recipeScale"]) == ("cook", 0.5)  # its batch ends with it
    assert plan["2026-12-14"]["kind"] == "cook"


def _today(monkeypatch, day: date) -> None:
    for module in (controller_config, plan_service):
        monkeypatch.setattr(module, "planner_today", lambda: day)


def test_config_write_keeps_todays_leftovers_of_an_earlier_cook(api_client: TestClient, user: TestUser, monkeypatch):
    _setup(api_client, user)
    days = _generate(api_client, user).json()
    assert [d["kind"] for d in days[:3]] == ["cook", "leftovers", "leftovers"]
    _today(monkeypatch, date(2026, 12, 8))

    assert api_client.post(f"{HH}/convenience", json={"name": "Pizza"}, headers=user.token).status_code == 201

    plan = _plan(api_client, user)
    for d in ("2026-12-08", "2026-12-09"):
        assert (plan[d]["kind"], plan[d]["cookedOn"], plan[d]["recipeId"]) == (
            "leftovers",
            "2026-12-07",
            days[0]["recipeId"],
        )
    assert plan["2026-12-07"]["mealplanEntryId"] == days[0]["mealplanEntryId"]  # the past is untouched


def test_generate_inside_a_batch_keeps_its_leftovers(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    days = _generate(api_client, user).json()

    resp = _generate(api_client, user, **{"from": "2026-12-08", "to": "2026-12-13"})
    assert resp.status_code == 200
    plan = _plan(api_client, user)
    assert [(plan[d]["kind"], plan[d]["cookedOn"]) for d in ("2026-12-08", "2026-12-09")] == [
        ("leftovers", "2026-12-07"),
        ("leftovers", "2026-12-07"),
    ]
    assert plan["2026-12-10"]["kind"] == "cook"
    assert plan["2026-12-07"]["recipeId"] == days[0]["recipeId"]


def test_generate_and_shuffle_never_rewrite_past_days(api_client: TestClient, user: TestUser, monkeypatch):
    from mealie.planner.services.daily import planner_daily

    _setup(api_client, user)
    api_client.get(f"{HH}/settings", headers=user.token)  # the daily job visits households with settings
    item = api_client.post(f"{HH}/convenience", json={"name": "Pizza", "stock": 3}, headers=user.token).json()
    api_client.post(f"{HH}/overrides", json={"date": "2026-12-07", "kind": "lazy"}, headers=user.token)
    before = _generate(api_client, user).json()[0]
    assert (before["kind"], before["convenienceItemId"]) == ("convenience", item["id"])

    _today(monkeypatch, date(2026, 12, 8))
    planner_daily(date(2026, 12, 8))
    assert api_client.post(f"{PLAN}/shuffle", json=WEEK, headers=user.token).status_code == 200
    assert _generate(api_client, user).status_code == 200
    planner_daily(date(2026, 12, 8))

    day = _plan(api_client, user)["2026-12-07"]
    assert (day["id"], day["consumed"], day["mealplanEntryId"]) == (before["id"], True, before["mealplanEntryId"])
    stock = next(c for c in api_client.get(f"{HH}/convenience", headers=user.token).json() if c["id"] == item["id"])
    assert stock["stock"] == 2  # deducted once


def test_explicit_unlock_wins_over_an_unchanged_note(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    _generate(api_client, user)
    assert api_client.patch(f"{PLAN}/2026-12-08", json={"note": "Guests"}, headers=user.token).json()["locked"]

    resp = api_client.patch(f"{PLAN}/2026-12-08", json={"locked": False, "note": "Guests"}, headers=user.token)
    assert resp.status_code == 200 and resp.json()["locked"] is False


def test_unlocked_note_only_entry_is_not_taken_for_a_mealie_edit(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    away = {"memberId": member["id"], "dateFrom": "2026-12-09", "dateTo": "2026-12-09"}
    api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token)
    _generate(api_client, user)
    resp = api_client.patch(f"{PLAN}/2026-12-09", json={"locked": False, "note": "Guests"}, headers=user.token)
    assert resp.json()["locked"] is False

    _generate(api_client, user)
    assert _plan(api_client, user)["2026-12-09"]["source"] == "generated"


def test_saving_unchanged_fields_does_not_lock(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    away = {"memberId": member["id"], "dateFrom": "2026-12-09", "dateTo": "2026-12-09"}
    api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token)
    _generate(api_client, user)

    for day in ("2026-12-08", "2026-12-09"):  # a leftovers day and a nobody_home day without entry
        resp = api_client.patch(f"{PLAN}/{day}", json={"locked": False, "note": ""}, headers=user.token)
        assert resp.status_code == 200 and resp.json()["locked"] is False


def test_note_on_a_day_without_entry_is_kept(api_client: TestClient, user: TestUser):
    (member,) = _setup(api_client, user)
    away = {"memberId": member["id"], "dateFrom": "2026-12-09", "dateTo": "2026-12-09"}
    api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token)
    _generate(api_client, user)

    resp = api_client.patch(f"{PLAN}/2026-12-09", json={"note": "Visiting grandma"}, headers=user.token)
    assert resp.status_code == 200
    assert (resp.json()["kind"], resp.json()["note"], resp.json()["locked"]) == (
        "nobody_home",
        "Visiting grandma",
        True,
    )
    # Mealie needs a recipe or a title on every entry, so a note-only entry shows its note as the title
    entry = _meal_on(api_client, user, "2026-12-09")
    assert (entry["recipeId"], entry["title"], entry["text"]) == (None, "Visiting grandma", "Visiting grandma")

    resp = api_client.patch(f"{PLAN}/2026-12-09", json={"note": "Grandma visits us"}, headers=user.token)
    assert _meal_on(api_client, user, "2026-12-09")["title"] == "Grandma visits us"

    # clearing the note leaves nothing for the entry to show, so it goes and the day stays locked
    resp = api_client.patch(f"{PLAN}/2026-12-09", json={"note": ""}, headers=user.token)
    assert (resp.json()["note"], resp.json()["locked"]) == ("", True)
    assert [e for e in _meals(api_client, user) if e["date"] == "2026-12-09"] == []


def test_making_tonights_recipe_does_not_replace_it(api_client: TestClient, user: TestUser, monkeypatch):
    _setup(api_client, user)
    cook = _generate(api_client, user).json()[0]
    _today(monkeypatch, date(2026, 12, 7))
    url = api_routes.recipes_slug_last_made(cook["recipe"]["slug"])
    assert api_client.patch(url, json={"timestamp": "2026-12-07T18:00:00"}, headers=user.token).status_code == 200

    assert api_client.post(f"{HH}/convenience", json={"name": "Pizza"}, headers=user.token).status_code == 201
    assert _plan(api_client, user)["2026-12-07"]["recipeId"] == cook["recipeId"]


def test_swap_replans_only_its_batch(api_client: TestClient, user: TestUser):
    _setup(api_client, user, recipes=12)
    days = _generate(api_client, user).json()
    assert [d["kind"] for d in days[:4]] == ["cook", "leftovers", "leftovers", "cook"]
    later = {d["date"]: (d["id"], d["recipeId"], d["mealplanEntryId"]) for d in days[3:]}

    other = next(r["id"] for r in api_client.get(f"{PLAN}/2026-12-07/suggestions", headers=user.token).json())
    assert api_client.patch(f"{PLAN}/2026-12-07", json={"recipeId": other}, headers=user.token).status_code == 200

    plan = _plan(api_client, user)
    assert [plan[d]["recipeId"] for d in ("2026-12-08", "2026-12-09")] == [other, other]
    assert {d: (plan[d]["id"], plan[d]["recipeId"], plan[d]["mealplanEntryId"]) for d in later} == later


def test_add_recipe_on_an_unplanned_date_creates_the_day(api_client: TestClient, user: TestUser):
    _setup(api_client, user, recipes=0)
    recipe = _recipe(user)
    assert api_client.patch(f"{PLAN}/2026-12-15", json={"locked": True}, headers=user.token).status_code == 404

    resp = api_client.patch(f"{PLAN}/2026-12-15", json={"recipeId": str(recipe.id), "locked": True}, headers=user.token)
    assert resp.status_code == 200
    day = resp.json()
    assert (day["kind"], day["recipeId"], day["locked"], day["source"]) == ("cook", str(recipe.id), True, "manual")
    assert (day["portions"], day["recipeScale"]) == (1, 0.5)  # 1 member, 2 servings
    entry = _meal_on_range(api_client, user, "2026-12-15", {"from": "2026-12-15", "to": "2026-12-15"})
    assert (entry["id"], entry["recipeId"]) == (day["mealplanEntryId"], str(recipe.id))


def test_generate_ending_mid_batch_replans_its_leftovers(api_client: TestClient, user: TestUser):
    _setup(api_client, user, recipes=12)
    days = _generate(api_client, user, seed=1).json()
    assert [d["kind"] for d in days[:3]] == ["cook", "leftovers", "leftovers"]

    resp = _generate(api_client, user, seed=2, **{"from": "2026-12-07", "to": "2026-12-08"})
    assert resp.status_code == 200
    plan = _plan(api_client, user)
    cook = plan["2026-12-07"]
    assert (plan["2026-12-09"]["kind"], plan["2026-12-09"]["recipeId"]) == ("leftovers", cook["recipeId"])
    assert cook["recipeScale"] == 1.5  # still covers three days
    assert _meal_on(api_client, user, "2026-12-09")["title"] == f"Leftovers: {cook['recipe']['name']}"


def test_newest_mood_period_wins_on_overlap(api_client: TestClient, user: TestUser):
    _member(api_client, user)
    old_tag, new_tag = _tag(user), _tag(user)
    _recipe(user, [old_tag], name="a " + random_string())
    newest = _recipe(user, [new_tag], name="b " + random_string())
    for tag in (old_tag, new_tag):
        body = {"dateFrom": "2026-12-07", "dateTo": "2026-12-13", "moodTagIds": [str(tag.id)]}
        assert api_client.post(f"{HH}/moods", json=body, headers=user.token).status_code == 201

    suggested = api_client.get(f"{PLAN}/2026-12-08/suggestions", headers=user.token).json()
    assert suggested[0]["id"] == str(newest.id)


def test_entry_titles_follow_the_users_language(api_client: TestClient, user: TestUser):
    _setup(api_client, user)
    rule = {"kind": "takeout", "rrule": "FREQ=WEEKLY;BYDAY=FR", "startDate": "2026-12-01", "label": "Pizza"}
    api_client.post(f"{HH}/rules", json=rule, headers=user.token)
    german = user.token | {"Accept-Language": "de-DE"}

    cook = api_client.post(f"{PLAN}/generate", json=WEEK, headers=german).json()[0]
    assert _meal_on(api_client, user, "2026-12-08")["title"] == f"Reste: {cook['recipe']['name']}"
    assert _meal_on(api_client, user, "2026-12-11")["title"] == "Essen zum Mitnehmen: Pizza"

    # titles written in German are still the planner's own when an English user re-plans
    assert _generate(api_client, user).status_code == 200
    plan = _plan(api_client, user)
    assert not any(d["locked"] for d in plan.values())
    assert _meal_on(api_client, user, "2026-12-11")["title"] == "Takeout: Pizza"


def test_plan_days_show_who_is_home_items_and_labels(api_client: TestClient, user: TestUser):
    _setup(api_client, user, members=0)
    anna, ben = _member(api_client, user, name="Anna"), _member(api_client, user, name="Ben")
    away = {"memberId": ben["id"], "dateFrom": "2026-12-08", "dateTo": "2026-12-08"}
    api_client.post(f"{HH}/attendance/exceptions", json=away, headers=user.token)
    rule = {"kind": "takeout", "rrule": "FREQ=WEEKLY;BYDAY=FR", "startDate": "2026-12-01", "label": "Pizza"}
    api_client.post(f"{HH}/rules", json=rule, headers=user.token)
    api_client.post(f"{HH}/convenience", json={"name": "Frosta", "stock": 5}, headers=user.token)
    api_client.post(f"{HH}/overrides", json={"date": "2026-12-07", "kind": "lazy"}, headers=user.token)
    api_client.post(
        f"{HH}/overrides", json={"date": "2026-12-13", "kind": "eat_out", "note": "Grandma"}, headers=user.token
    )
    _generate(api_client, user)

    plan = _plan(api_client, user)
    assert sorted(plan["2026-12-09"]["membersHome"]) == [anna["name"], ben["name"]]
    assert plan["2026-12-08"]["membersHome"] == [anna["name"]]
    assert (plan["2026-12-11"]["kind"], plan["2026-12-11"]["label"]) == ("takeout", "Pizza")
    assert (plan["2026-12-13"]["kind"], plan["2026-12-13"]["label"]) == ("eat_out", "Grandma")
    assert (plan["2026-12-07"]["kind"], plan["2026-12-07"]["convenienceItemName"]) == ("convenience", "Frosta")
    assert plan["2026-12-09"]["label"] == "" and plan["2026-12-09"]["convenienceItemName"] is None


def _meal_on_range(api_client: TestClient, user: TestUser, day: str, week: dict) -> dict:
    return next(e for e in _meals(api_client, user, week["from"], week["to"]) if e["date"] == day)
