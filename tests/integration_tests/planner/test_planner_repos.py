from datetime import date
from uuid import uuid4

from sqlalchemy.orm import Session

from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import (
    PlanDaySave,
    PlannerAttendanceExceptionSave,
    PlannerAttendancePatternSave,
    PlannerHouseholdSettingsSave,
    PlannerMemberPreferenceSave,
    PlannerMemberSave,
    PlannerMoodPeriodSave,
    PlannerRecipeProfileSave,
    PlannerTagDimensionSave,
)
from mealie.schema.meal_plan.new_meal import PlanEntrySave
from mealie.schema.recipe.recipe import RecipeDraft
from mealie.schema.recipe.recipe_organizers import TagSave
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


def _repos(session: Session, user: TestUser) -> PlannerRepos:
    return PlannerRepos(session, user._group_id, user._household_id)


def _member(user: TestUser, name: str = "A") -> PlannerMemberSave:
    return PlannerMemberSave(group_id=user._group_id, household_id=user._household_id, name=name)


def _tag(user: TestUser):
    return user.repos.tags.create(TagSave(name=random_string(), group_id=user._group_id))


def test_household_repos_are_scoped(session: Session, unique_user: TestUser, h2_user: TestUser):
    _repos(session, unique_user).members.create(_member(unique_user))

    assert len(_repos(session, unique_user).members.get_all()) == 1
    assert _repos(session, h2_user).members.get_all() == []


def test_member_delete_cascades(session: Session, unique_user: TestUser):
    repos = _repos(session, unique_user)
    scope = {"group_id": unique_user._group_id, "household_id": unique_user._household_id}
    tag = _tag(unique_user)

    member = repos.members.create(_member(unique_user))
    repos.preferences.create(PlannerMemberPreferenceSave(member_id=member.id, tag_id=tag.id, level="love", **scope))
    repos.pattern.create(PlannerAttendancePatternSave(member_id=member.id, weekday=0, home=False, **scope))
    repos.exceptions.create(
        PlannerAttendanceExceptionSave(
            member_id=member.id, date_from=date(2026, 1, 1), date_to=date(2026, 1, 3), home=False, **scope
        )
    )
    assert len(repos.preferences.get_all()) == 1

    repos.members.delete(member.id)

    assert repos.preferences.get_all() == []
    assert repos.pattern.get_all() == []
    assert repos.exceptions.get_all() == []


def test_deleting_recipe_nulls_plan_day_recipe(session: Session, unique_user: TestUser):
    repos = _repos(session, unique_user)
    recipe = unique_user.repos.recipes.create(
        RecipeDraft(user_id=unique_user.user_id, group_id=unique_user._group_id, name=random_string())
    )
    day = repos.plan_days.create(
        PlanDaySave(
            group_id=unique_user._group_id,
            household_id=unique_user._household_id,
            date=date(2026, 2, 1),
            kind="cook",
            recipe_id=recipe.id,
            portions=2.0,
            recipe_scale=1.0,
            flags=["missing_servings"],
        )
    )
    assert day.flags == ["missing_servings"]

    unique_user.repos.recipes.delete(recipe.slug)
    session.expire_all()  # the ORM backref nulls the column (SQLite doesn't enforce ON DELETE); drop stale instances

    assert repos.plan_days.get_one(day.id).recipe_id is None


def test_settings_defaults_and_group_scoped_repos(session: Session, unique_user: TestUser):
    repos = _repos(session, unique_user)
    settings = repos.settings.create(
        PlannerHouseholdSettingsSave(group_id=unique_user._group_id, household_id=unique_user._household_id)
    )
    assert settings.default_horizon_weeks == 4
    assert settings.effort_by_weekday["0"] == ["fast", "normal"]
    assert settings.effort_by_weekday["6"] == ["fast", "normal", "elaborate"]

    tag = _tag(unique_user)
    repos.tag_dimensions.create(
        PlannerTagDimensionSave(group_id=unique_user._group_id, tag_id=tag.id, dimension="mood")
    )
    recipe = unique_user.repos.recipes.create(
        RecipeDraft(user_id=unique_user.user_id, group_id=unique_user._group_id, name=random_string())
    )
    profile = repos.recipe_profiles.create(
        PlannerRecipeProfileSave(group_id=unique_user._group_id, recipe_id=recipe.id)
    )
    assert (profile.keeps_days, profile.batch_friendly, profile.effort_override) == (3, True, None)


def test_mood_period_roundtrips_uuid_lists(session: Session, unique_user: TestUser):
    repos = _repos(session, unique_user)
    tag_ids = [_tag(unique_user).id, _tag(unique_user).id]
    ranking = [uuid4(), uuid4()]

    created = repos.moods.create(
        PlannerMoodPeriodSave(
            group_id=unique_user._group_id,
            household_id=unique_user._household_id,
            date_from=date(2026, 3, 1),
            date_to=date(2026, 3, 7),
            mood_tag_ids=tag_ids,
            ai_ranking=ranking,
        )
    )
    session.expire_all()
    stored = repos.moods.get_one(created.id)

    assert stored.mood_tag_ids == tag_ids
    assert stored.ai_ranking == ranking


def test_deleting_recipe_deletes_its_profile(session: Session, unique_user: TestUser):
    repos = _repos(session, unique_user)
    recipe = unique_user.repos.recipes.create(
        RecipeDraft(user_id=unique_user.user_id, group_id=unique_user._group_id, name=random_string())
    )
    repos.recipe_profiles.create(PlannerRecipeProfileSave(group_id=unique_user._group_id, recipe_id=recipe.id))

    unique_user.repos.recipes.delete(recipe.slug)
    session.expire_all()

    assert [p for p in repos.recipe_profiles.get_all() if p.recipe_id == recipe.id] == []


def test_deleting_mealplan_entry_nulls_plan_day_entry(session: Session, unique_user: TestUser):
    repos = _repos(session, unique_user)
    entry = unique_user.repos.meals.create(
        PlanEntrySave(date=date(2026, 4, 1), title="x", user_id=unique_user.user_id, group_id=unique_user._group_id)
    )
    day = repos.plan_days.create(
        PlanDaySave(
            group_id=unique_user._group_id,
            household_id=unique_user._household_id,
            date=date(2026, 4, 1),
            kind="eat_out",
            mealplan_entry_id=entry.id,
        )
    )
    assert day.mealplan_entry_id == entry.id

    unique_user.repos.meals.delete(entry.id)
    session.expire_all()

    assert repos.plan_days.get_one(day.id).mealplan_entry_id is None
