"""Loads planner and Mealie rows into the engine's PlanInput.

SQLite doesn't enforce foreign keys, so every reference to a tag, recipe, user or convenience item is
checked against the rows that still exist.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from mealie.db.models.household import HouseholdToRecipe
from mealie.db.models.recipe.recipe import RecipeModel
from mealie.db.models.recipe.tag import Tag
from mealie.db.models.users.users import User
from mealie.planner.engine.types import (
    AttendanceException,
    ConvenienceItem,
    DayKind,
    Dimension,
    EatOutRule,
    Effort,
    EngineSettings,
    Filters,
    Member,
    MoodPeriod,
    PlanDay,
    PlanInput,
    PrefLevel,
    RecipeCandidate,
)
from mealie.planner.models import PlannerPlanDay, PlannerRecipeProfile
from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import PlannerFilters
from mealie.repos.repository_factory import AllRepositories


def is_orphan(day: PlannerPlanDay) -> bool:
    """A cook or leftovers day whose recipe was deleted; it is planned again as if unlocked."""
    return day.kind in ("cook", "leftovers") and day.recipe_id is None


def plan_rows(prepos: PlannerRepos, start: date, end: date) -> list[PlannerPlanDay]:
    stmt = select(PlannerPlanDay).where(
        PlannerPlanDay.household_id == prepos.household_id, PlannerPlanDay.date >= start, PlannerPlanDay.date <= end
    )
    return list(prepos.session.scalars(stmt.order_by(PlannerPlanDay.date)))


def account_ids(prepos: PlannerRepos, user_ids: set[UUID]) -> set[UUID]:
    """The subset of `user_ids` whose user still exists."""
    if not user_ids:
        return set()
    return set(prepos.session.scalars(select(User.id).where(User.id.in_(user_ids))))


def load_recipes(prepos: PlannerRepos) -> list[RecipeCandidate]:
    session = prepos.session
    last_made = dict(
        session.execute(
            select(HouseholdToRecipe.recipe_id, HouseholdToRecipe.last_made).where(
                HouseholdToRecipe.household_id == prepos.household_id
            )
        ).all()
    )
    # cooking a planned dinner sets `last_made` to its date (Mealie's "I made this" or nightly task): that is the plan
    # itself, not earlier history, so it must not exclude the recipe from its own day (or its batch's re-plan)
    planned = set(
        session.execute(
            select(PlannerPlanDay.recipe_id, PlannerPlanDay.date).where(
                PlannerPlanDay.household_id == prepos.household_id, PlannerPlanDay.kind == "cook"
            )
        ).all()
    )
    profiles = {
        p.recipe_id: p
        for p in session.scalars(select(PlannerRecipeProfile).where(PlannerRecipeProfile.group_id == prepos.group_id))
    }
    recipes = session.scalars(
        select(RecipeModel)
        # as in Mealie's recipe lists: a recipe whose owner is gone has no household and can't be shown
        .where(RecipeModel.group_id == prepos.group_id, RecipeModel.household_id.is_not(None))
        .options(selectinload(RecipeModel.tags), selectinload(RecipeModel.favorited_by))
    )
    out = []
    for r in recipes:
        profile = profiles.get(r.id)
        made_at = last_made.get(r.id)
        made = made_at.date() if made_at else None
        if (r.id, made) in planned:
            made = None
        out.append(
            RecipeCandidate(
                id=r.id,
                name=r.name,
                tag_ids=frozenset(t.id for t in r.tags),
                total_time_seconds=r.total_time_seconds,
                prep_time_seconds=r.prep_time_seconds,
                servings=r.recipe_servings or 0,
                rating=r.rating,
                favorited_by=frozenset(u.id for u in r.favorited_by),
                last_made=made,
                keeps_days=profile.keeps_days if profile else 3,
                batch_friendly=profile.batch_friendly if profile else True,
                effort_override=cast(Effort | None, profile.effort_override) if profile else None,
            )
        )
    return out


def existing_tag_ids(prepos: PlannerRepos) -> set[UUID]:
    return set(prepos.session.scalars(select(Tag.id).where(Tag.group_id == prepos.group_id)))


def to_filters(prepos: PlannerRepos, filters: PlannerFilters | None) -> Filters | None:
    if filters is None:
        return None
    favorites_of: set[UUID] = set()
    if filters.favorites_only:
        favorites_of = account_ids(prepos, {mem.user_id for mem in prepos.members.get_all() if mem.user_id})
    tags: dict[Dimension, frozenset[UUID]] = {
        "cuisine": frozenset(filters.cuisine),
        "mood": frozenset(filters.mood),
        "flavor": frozenset(filters.flavor),
    }
    return Filters(
        tags={k: v for k, v in tags.items() if v},
        efforts=frozenset(filters.efforts),
        favorites_of=frozenset(favorites_of),
    )


def _settings(prepos: PlannerRepos) -> EngineSettings:
    rows = prepos.settings.get_all(limit=1)
    if not rows:
        return EngineSettings()
    return EngineSettings(
        variety_window_days=rows[0].variety_window_days,
        max_batch_days=rows[0].max_batch_days,
        effort_by_weekday={int(k): frozenset(v) for k, v in rows[0].effort_by_weekday.items()},
    )


def load_household(prepos: PlannerRepos, start: date, end: date) -> PlanInput:
    """Who is home and which rules and overrides apply from `start` to `end`; no recipes or plan state."""
    members = [mem for mem in prepos.members.get_all() if mem.active]
    member_ids = {mem.id for mem in members}
    accounts = account_ids(prepos, {mem.user_id for mem in members if mem.user_id})
    return PlanInput(
        start=start,
        end=end,
        members=tuple(
            Member(mem.id, mem.portion_factor, mem.user_id if mem.user_id in accounts else None) for mem in members
        ),
        pattern={(p.member_id, p.weekday): p.home for p in prepos.pattern.get_all()},
        # creation order: on overlap the most recently created exception wins
        exceptions=tuple(
            AttendanceException(e.member_id, e.date_from, e.date_to, e.home)
            for e in prepos.exceptions.get_all(order_by="created_at", order_descending=False)
            if e.member_id in member_ids
        ),
        rules=tuple(
            EatOutRule(r.kind, r.rrule, r.start_date, r.end_date, r.label) for r in prepos.rules.get_all() if r.active
        ),
        overrides={o.date: o.kind for o in prepos.overrides.get_all() if start <= o.date <= end},
        moods=(),
        recipes=(),
        preferences={},
        convenience=(),
        settings=EngineSettings(),
        locked={},
        history={},
        filters=None,
        seed=0,
    )


def load_input(
    prepos: PlannerRepos,
    repos: AllRepositories,
    start: date,
    end: date,
    filters: PlannerFilters | None,
    seed: int,
) -> PlanInput:
    household = load_household(prepos, start, end)
    tag_ids = existing_tag_ids(prepos)
    recipes = load_recipes(prepos)
    recipe_ids = {r.id for r in recipes}
    settings = _settings(prepos)
    member_ids = {mem.id for mem in household.members}

    preferences: dict[UUID, dict[UUID, PrefLevel]] = defaultdict(dict)
    for p in prepos.preferences.get_all():
        if p.member_id in member_ids and p.tag_id in tag_ids:
            preferences[p.member_id][p.tag_id] = p.level

    items = {c.id: c for c in prepos.convenience.get_all() if c.feeds > 0}

    locked: dict[date, PlanDay] = {}
    for row in plan_rows(prepos, start, end):
        if not row.locked or is_orphan(row):
            continue
        item_id = row.convenience_item_id if row.convenience_item_id in items else None  # missing item: "buy"
        locked[row.date] = PlanDay(
            date=row.date,
            kind=cast(DayKind, row.kind),
            portions=row.portions,
            recipe_id=row.recipe_id,
            cooked_on=row.cooked_on,
            recipe_scale=row.recipe_scale,
            convenience_item_id=item_id,
            convenience_units=row.convenience_units if item_id else 0,
            locked=True,
            flags=frozenset(row.flags or []),
        )

    history: dict[UUID, list[date]] = defaultdict(list)
    for row in plan_rows(prepos, start - timedelta(days=settings.variety_window_days), start - timedelta(days=1)):
        if row.kind == "cook" and row.recipe_id:
            history[row.recipe_id].append(row.date)

    return replace(
        household,
        moods=tuple(
            MoodPeriod(
                mp.date_from,
                mp.date_to,
                frozenset(t for t in mp.mood_tag_ids if t in tag_ids),
                tuple(r for r in mp.ai_ranking if r in recipe_ids) if mp.ai_ranking is not None else None,
            )
            # newest first: on overlap the engine takes the first matching period, i.e. the most recently created
            for mp in prepos.moods.get_all(order_by="created_at", order_descending=True)
        ),
        recipes=tuple(recipes),
        preferences=dict(preferences),
        convenience=tuple(ConvenienceItem(c.id, c.name, c.feeds, c.stock) for c in items.values()),
        settings=settings,
        locked=locked,
        history={k: tuple(v) for k, v in history.items()},
        filters=to_filters(prepos, filters),
        seed=seed,
        tag_dimension={d.tag_id: d.dimension for d in prepos.tag_dimensions.get_all() if d.tag_id in tag_ids},
    )
