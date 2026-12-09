from uuid import uuid4

from fastapi.testclient import TestClient

from mealie.planner.services.plan_service import PlanService
from mealie.schema.recipe.recipe import RecipeDraft
from mealie.schema.recipe.recipe_organizers import TagSave
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser

HH = "/api/households/smart-planner"
GRP = "/api/groups/smart-planner"


def _tag(user: TestUser):
    return user.repos.tags.create(TagSave(name=random_string(), group_id=user._group_id))


def _member(api_client: TestClient, user: TestUser, name: str = "Anna") -> dict:
    resp = api_client.post(f"{HH}/members", json={"name": name}, headers=user.token)
    assert resp.status_code == 201
    return resp.json()


def test_crud_member_and_preferences(api_client: TestClient, unique_user: TestUser):
    member = _member(api_client, unique_user)
    tag = _tag(unique_user)

    resp = api_client.put(
        f"{HH}/members/{member['id']}/preferences",
        json=[{"tagId": str(tag.id), "level": "love"}],
        headers=unique_user.token,
    )
    assert resp.status_code == 200

    listed = api_client.get(f"{HH}/members", headers=unique_user.token).json()
    mine = next(m for m in listed if m["id"] == member["id"])
    assert mine["preferences"] == [{"tagId": str(tag.id), "level": "love"}]

    resp = api_client.put(
        f"{HH}/members/{member['id']}", json={"name": "Anna B", "portionFactor": 0.5}, headers=unique_user.token
    )
    assert resp.json()["name"] == "Anna B"

    assert api_client.delete(f"{HH}/members/{member['id']}", headers=unique_user.token).status_code == 200
    assert api_client.get(f"{HH}/members/{member['id']}", headers=unique_user.token).status_code == 404


def test_settings_write_requires_household_manage(
    api_client: TestClient, unique_user: TestUser, unprivileged_user: TestUser
):
    assert api_client.get(f"{HH}/settings", headers=unprivileged_user.token).status_code == 200
    assert api_client.put(f"{HH}/settings", json={}, headers=unprivileged_user.token).status_code == 403

    resp = api_client.put(f"{HH}/settings", json={"maxBatchDays": 2}, headers=unique_user.token)
    assert resp.status_code == 200
    assert api_client.get(f"{HH}/settings", headers=unique_user.token).json()["maxBatchDays"] == 2


def test_member_writes_require_household_manage(api_client: TestClient, unprivileged_user: TestUser):
    resp = api_client.post(f"{HH}/members", json={"name": "x"}, headers=unprivileged_user.token)
    assert resp.status_code == 403


def test_tag_dimensions_write_requires_organize(
    api_client: TestClient, unique_user: TestUser, unprivileged_user: TestUser
):
    tag = _tag(unique_user)
    body = [{"tagId": str(tag.id), "dimension": "cuisine"}]
    assert api_client.put(f"{GRP}/tag-dimensions", json=body, headers=unprivileged_user.token).status_code == 403
    assert api_client.put(f"{GRP}/recipe-profiles", json=[], headers=unprivileged_user.token).status_code == 403

    assert api_client.put(f"{GRP}/tag-dimensions", json=body, headers=unique_user.token).status_code == 200
    listed = api_client.get(f"{GRP}/tag-dimensions", headers=unprivileged_user.token).json()
    assert [d["tagId"] for d in listed] == [str(tag.id)]


def test_recipe_profiles_upsert_by_recipe(api_client: TestClient, unique_user: TestUser):
    recipe = unique_user.repos.recipes.create(
        RecipeDraft(name=random_string(), user_id=unique_user.user_id, group_id=unique_user._group_id)
    )
    url = f"{GRP}/recipe-profiles"
    for keeps in (2, 5):
        resp = api_client.put(url, json=[{"recipeId": str(recipe.id), "keepsDays": keeps}], headers=unique_user.token)
        assert resp.status_code == 200
    listed = api_client.get(url, headers=unique_user.token).json()
    assert [(p["recipeId"], p["keepsDays"]) for p in listed] == [(str(recipe.id), 5)]


def test_pattern_and_exceptions(api_client: TestClient, unique_user: TestUser):
    member = _member(api_client, unique_user)
    pattern = [{"memberId": member["id"], "weekday": 2, "home": False}]
    assert api_client.put(f"{HH}/attendance/pattern", json=pattern, headers=unique_user.token).status_code == 200
    got = api_client.get(f"{HH}/attendance/pattern", headers=unique_user.token).json()
    assert [(p["memberId"], p["weekday"], p["home"]) for p in got] == [(member["id"], 2, False)]

    dup = pattern + pattern
    assert api_client.put(f"{HH}/attendance/pattern", json=dup, headers=unique_user.token).status_code == 422

    exc = {"memberId": member["id"], "dateFrom": "2026-12-01", "dateTo": "2026-12-03"}
    resp = api_client.post(f"{HH}/attendance/exceptions", json=exc, headers=unique_user.token)
    assert resp.status_code == 201
    exc_id = resp.json()["id"]
    resp = api_client.put(f"{HH}/attendance/exceptions/{exc_id}", json=exc | {"home": True}, headers=unique_user.token)
    assert resp.json()["home"] is True
    assert api_client.delete(f"{HH}/attendance/exceptions/{exc_id}", headers=unique_user.token).status_code == 200

    bad = exc | {"memberId": str(uuid4())}
    assert api_client.post(f"{HH}/attendance/exceptions", json=bad, headers=unique_user.token).status_code == 404


def _rule(rrule: str, start: str = "2026-12-01") -> dict:
    return {"kind": "eat_out", "rrule": rrule, "startDate": start}


def test_invalid_rrule_rejected(api_client: TestClient, unique_user: TestUser):
    url = f"{HH}/rules"
    for bad in ("FREQ=SOMETIMES", "FREQ=WEEKLY;UNTIL=20261231T000000Z", "FREQ=SECONDLY", "FREQ=HOURLY"):
        assert api_client.post(url, json=_rule(bad), headers=unique_user.token).status_code == 422
    backwards = _rule("FREQ=DAILY") | {"endDate": "2026-11-01"}
    assert api_client.post(url, json=backwards, headers=unique_user.token).status_code == 422


def test_reversed_date_ranges_rejected(api_client: TestClient, unique_user: TestUser):
    member = _member(api_client, unique_user)
    exc = {"memberId": member["id"], "dateFrom": "2026-12-05", "dateTo": "2026-12-01"}
    assert api_client.post(f"{HH}/attendance/exceptions", json=exc, headers=unique_user.token).status_code == 422
    mood = {"dateFrom": "2026-12-05", "dateTo": "2026-12-01"}
    assert api_client.post(f"{HH}/moods", json=mood, headers=unique_user.token).status_code == 422


def test_rule_preview_returns_next_five(api_client: TestClient, unique_user: TestUser):
    resp = api_client.post(f"{HH}/rules", json=_rule("FREQ=WEEKLY;BYDAY=FR"), headers=unique_user.token)
    assert resp.status_code == 201
    rule_id = resp.json()["id"]

    resp = api_client.get(f"{HH}/rules/{rule_id}/preview?count=5&from=2026-12-01", headers=unique_user.token)
    assert resp.json() == ["2026-12-04", "2026-12-11", "2026-12-18", "2026-12-25", "2027-01-01"]

    for bad_count in (0, -1, 51):
        url = f"{HH}/rules/{rule_id}/preview?count={bad_count}"
        assert api_client.get(url, headers=unique_user.token).status_code == 422

    # default start is max(today, rule start): with a far-future rule it begins at the rule start
    far = api_client.post(f"{HH}/rules", json=_rule("FREQ=DAILY", "2999-01-01"), headers=unique_user.token).json()
    resp = api_client.get(f"{HH}/rules/{far['id']}/preview?count=2", headers=unique_user.token)
    assert resp.json() == ["2999-01-01", "2999-01-02"]


def test_other_household_gets_404(api_client: TestClient, unique_user: TestUser, h2_user: TestUser):
    member = _member(api_client, unique_user)
    assert api_client.get(f"{HH}/members/{member['id']}", headers=h2_user.token).status_code == 404
    assert api_client.get(f"{HH}/members", headers=h2_user.token).json() == []


def test_overrides_moods(api_client: TestClient, unique_user: TestUser):
    url = f"{HH}/overrides"
    resp = api_client.post(url, json={"date": "2026-12-24", "kind": "eat_out"}, headers=unique_user.token)
    assert resp.status_code == 201
    # second post for the same date replaces it
    resp = api_client.post(url, json={"date": "2026-12-24", "kind": "lazy"}, headers=unique_user.token)
    assert resp.status_code == 201
    listed = api_client.get(url, headers=unique_user.token).json()
    assert [(o["date"], o["kind"]) for o in listed] == [("2026-12-24", "lazy")]
    assert api_client.delete(f"{url}/2026-12-24", headers=unique_user.token).status_code == 200
    assert api_client.delete(f"{url}/2026-12-24", headers=unique_user.token).status_code == 404

    tag = _tag(unique_user)
    mood = {"dateFrom": "2026-12-01", "dateTo": "2026-12-07", "moodTagIds": [str(tag.id)]}
    resp = api_client.post(f"{HH}/moods", json=mood, headers=unique_user.token)
    assert resp.status_code == 201
    mood_id = resp.json()["id"]
    resp = api_client.put(f"{HH}/moods/{mood_id}", json=mood | {"dateTo": "2026-12-09"}, headers=unique_user.token)
    assert resp.json()["dateTo"] == "2026-12-09"
    assert resp.json()["moodTagIds"] == [str(tag.id)]
    assert api_client.delete(f"{HH}/moods/{mood_id}", headers=unique_user.token).status_code == 200


def test_convenience_adjust_never_below_zero(api_client: TestClient, unique_user: TestUser):
    url = f"{HH}/convenience"
    resp = api_client.post(url, json={"name": "Pizza", "feeds": 2, "stock": 2}, headers=unique_user.token)
    assert resp.status_code == 201
    item_id = resp.json()["id"]

    resp = api_client.post(f"{url}/{item_id}/adjust", json={"delta": 3}, headers=unique_user.token)
    assert resp.json()["stock"] == 5
    resp = api_client.post(f"{url}/{item_id}/adjust", json={"delta": -99}, headers=unique_user.token)
    assert resp.json()["stock"] == 0

    assert api_client.post(url, json={"name": "x", "feeds": 0}, headers=unique_user.token).status_code == 422
    assert (
        api_client.put(f"{url}/{item_id}", json={"name": "x", "feeds": -1}, headers=unique_user.token).status_code
        == 422
    )


def test_mutations_notify_config_changed(api_client: TestClient, unique_user: TestUser, monkeypatch):
    calls = []
    monkeypatch.setattr(PlanService, "recalculate_from", lambda _self, day: calls.append(day))
    api_client.post(f"{HH}/overrides", json={"date": "2026-12-30", "kind": "cook"}, headers=unique_user.token)
    api_client.get(f"{HH}/overrides", headers=unique_user.token)
    assert [c.isoformat() for c in calls] == ["2026-12-30"]


class _FakeAI:
    mode = "ok"
    calls = 0
    ids: list = []

    def __init__(self, repos):
        pass

    async def get_response(self, prompt, message, *, response_schema):
        type(self).calls += 1
        if type(self).mode == "fail":
            raise RuntimeError("down")
        return response_schema(recipe_ids=type(self).ids)


def test_mood_ai_ranking_and_fallback(api_client: TestClient, unique_user: TestUser, monkeypatch):
    from mealie.planner.routes import controller_config

    monkeypatch.setattr(controller_config, "OpenAIService", _FakeAI)
    recipe = unique_user.repos.recipes.create(
        RecipeDraft(name=random_string(), user_id=unique_user.user_id, group_id=unique_user._group_id)
    )
    _FakeAI.ids, _FakeAI.calls = [recipe.id], 0
    mood = {"dateFrom": "2026-12-01", "dateTo": "2026-12-07", "aiPrompt": "cozy"}

    # AI disabled in the household settings: no call, no fallback notice
    body = api_client.post(f"{HH}/moods", json=mood, headers=unique_user.token).json()
    assert (_FakeAI.calls, body["aiFallback"], body["aiRanking"]) == (0, False, None)

    settings = api_client.get(f"{HH}/settings", headers=unique_user.token).json()
    api_client.put(f"{HH}/settings", json=settings | {"aiMoodEnabled": True}, headers=unique_user.token)

    _FakeAI.mode = "fail"
    body = api_client.post(f"{HH}/moods", json=mood, headers=unique_user.token).json()
    assert (_FakeAI.calls, body["aiFallback"], body["aiRanking"]) == (1, True, None)

    _FakeAI.mode = "ok"
    resp = api_client.put(f"{HH}/moods/{body['id']}", json=mood, headers=unique_user.token)
    assert (resp.json()["aiFallback"], resp.json()["aiRanking"]) == (False, [str(recipe.id)])
    stored = next(m for m in api_client.get(f"{HH}/moods", headers=unique_user.token).json() if m["id"] == body["id"])
    assert stored["aiRanking"] == [str(recipe.id)]


def test_member_values_are_validated(api_client: TestClient, unique_user: TestUser, h2_user: TestUser):
    for factor in (-0.5, 10.5):
        body = {"name": "x", "portionFactor": factor}
        assert api_client.post(f"{HH}/members", json=body, headers=unique_user.token).status_code == 422
    foreign = {"name": "x", "userId": str(h2_user.user_id)}
    assert api_client.post(f"{HH}/members", json=foreign, headers=unique_user.token).status_code == 422
    unknown = {"name": "x", "userId": str(uuid4())}
    assert api_client.post(f"{HH}/members", json=unknown, headers=unique_user.token).status_code == 422

    own = {"name": "x", "userId": str(unique_user.user_id), "portionFactor": 0}
    member = api_client.post(f"{HH}/members", json=own, headers=unique_user.token)
    assert member.status_code == 201
    url = f"{HH}/members/{member.json()['id']}"
    assert api_client.put(url, json=foreign, headers=unique_user.token).status_code == 422


def test_settings_values_are_validated(api_client: TestClient, unique_user: TestUser):
    for bad in (
        {"defaultHorizonWeeks": 0},
        {"defaultHorizonWeeks": 53},
        {"varietyWindowDays": -1},
        {"varietyWindowDays": 366},
        {"maxBatchDays": 0},
        {"maxBatchDays": 15},
        {"effortByWeekday": {"7": ["fast"]}},
        {"effortByWeekday": {"mon": ["fast"]}},
        {"effortByWeekday": {"0": ["slow"]}},
    ):
        assert api_client.put(f"{HH}/settings", json=bad, headers=unique_user.token).status_code == 422, bad
    good = {"defaultHorizonWeeks": 52, "varietyWindowDays": 0, "maxBatchDays": 14, "effortByWeekday": {"6": []}}
    assert api_client.put(f"{HH}/settings", json=good, headers=unique_user.token).status_code == 200


def test_recipe_profile_keeps_days_bounds(api_client: TestClient, unique_user: TestUser):
    recipe = unique_user.repos.recipes.create(
        RecipeDraft(name=random_string(), user_id=unique_user.user_id, group_id=unique_user._group_id)
    )
    url = f"{GRP}/recipe-profiles"
    for keeps, status in ((0, 422), (31, 422), (1, 200), (30, 200)):
        body = [{"recipeId": str(recipe.id), "keepsDays": keeps}]
        assert api_client.put(url, json=body, headers=unique_user.token).status_code == status, keeps
