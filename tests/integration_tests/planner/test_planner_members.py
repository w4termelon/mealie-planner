from collections import Counter

from fastapi.testclient import TestClient

from tests.utils import api_routes
from tests.utils.factories import random_email, random_string
from tests.utils.fixture_schemas import TestUser

HH = "/api/households/smart-planner"


def _members(api_client: TestClient, user: TestUser) -> list[dict]:
    resp = api_client.get(f"{HH}/members", headers=user.token)
    assert resp.status_code == 200
    return resp.json()


def _join(api_client: TestClient, admin_token: dict, owner: TestUser, full_name: str = "") -> str:
    """Creates another account in the owner's household and returns its id."""
    me = api_client.get(api_routes.users_self, headers=owner.token).json()
    data = {
        "fullName": full_name,
        "username": random_string(),
        "email": random_email(),
        "password": "useruser",
        "group": me["group"],
        "household": me["household"],
        "tokens": [],
    }
    resp = api_client.post(api_routes.admin_users, json=data, headers=admin_token)
    assert resp.status_code == 201
    return resp.json()["id"]


def _own(members: list[dict], user_id) -> dict:
    (member,) = [m for m in members if m["userId"] == str(user_id)]
    return member


def test_household_accounts_become_members(api_client: TestClient, admin_token: dict, unique_user_fn_scoped: TestUser):
    owner = unique_user_fn_scoped
    member = _own(_members(api_client, owner), owner.user_id)
    assert member["name"] == owner.full_name
    assert member["portionFactor"] == 1 and member["active"]

    joined = _join(api_client, admin_token, owner, full_name="Later Joiner")
    members = _members(api_client, owner)
    assert _own(members, joined)["name"] == "Later Joiner"

    again = _members(api_client, owner)
    assert len(again) == len(members)
    assert all(n == 1 for n in Counter(m["userId"] for m in again if m["userId"]).values())


def test_account_without_full_name_uses_username(
    api_client: TestClient, admin_token: dict, unique_user_fn_scoped: TestUser
):
    owner = unique_user_fn_scoped
    joined = _join(api_client, admin_token, owner)
    username = api_client.get(f"{api_routes.admin_users}/{joined}", headers=admin_token).json()["username"]
    assert _own(_members(api_client, owner), joined)["name"] == username


def test_linked_member_stays(api_client: TestClient, unique_user_fn_scoped: TestUser):
    owner = unique_user_fn_scoped
    member = _own(_members(api_client, owner), owner.user_id)
    url = f"{HH}/members/{member['id']}"

    assert api_client.delete(url, headers=owner.token).status_code == 422
    unlinked = {"name": "Someone", "userId": None}
    assert api_client.put(url, json=unlinked, headers=owner.token).status_code == 422

    switched_off = {"name": member["name"], "userId": member["userId"], "active": False, "portionFactor": 0.5}
    resp = api_client.put(url, json=switched_off, headers=owner.token)
    assert resp.status_code == 200
    assert not resp.json()["active"]
    assert len([m for m in _members(api_client, owner) if m["userId"] == str(owner.user_id)]) == 1


def test_guest_member_can_be_deleted(api_client: TestClient, unique_user_fn_scoped: TestUser):
    owner = unique_user_fn_scoped
    resp = api_client.post(f"{HH}/members", json={"name": "Guest"}, headers=owner.token)
    assert resp.status_code == 201
    assert api_client.delete(f"{HH}/members/{resp.json()['id']}", headers=owner.token).status_code == 200


def test_account_links_to_one_member(api_client: TestClient, unique_user_fn_scoped: TestUser):
    owner = unique_user_fn_scoped
    _members(api_client, owner)
    resp = api_client.post(f"{HH}/members", json={"name": "Twin", "userId": str(owner.user_id)}, headers=owner.token)
    assert resp.status_code == 422


def test_plan_requests_add_members(api_client: TestClient, unique_user_fn_scoped: TestUser):
    """Generating a plan works before anyone opened the member list."""
    owner = unique_user_fn_scoped
    body = {"from": "2026-12-14", "to": "2026-12-14"}
    resp = api_client.post(f"{HH}/plan/generate", json=body, headers=owner.token)
    assert resp.status_code == 200, resp.text
