from dataclasses import replace
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from mealie.planner.engine.types import EngineSettings, Member, PlanInput, RecipeCandidate


def member(factor: float = 1.0, user_id: UUID | None = None) -> Member:
    return Member(id=uuid4(), portion_factor=factor, user_id=user_id)


def recipe(**kw: Any) -> RecipeCandidate:
    defaults: dict[str, Any] = {
        "id": uuid4(),
        "name": "Recipe",
        "tag_ids": frozenset(),
        "total_time_seconds": 1200,
        "prep_time_seconds": None,
        "servings": 4,
        "rating": None,
        "favorited_by": frozenset(),
        "last_made": None,
    }
    return RecipeCandidate(**{**defaults, **kw})


def plan_input(start: date, end: date, **overrides: Any) -> PlanInput:
    base = PlanInput(
        start=start,
        end=end,
        members=(),
        pattern={},
        exceptions=(),
        rules=(),
        overrides={},
        moods=(),
        recipes=(),
        preferences={},
        convenience=(),
        settings=EngineSettings(),
        locked={},
        history={},
        filters=None,
        seed=1,
    )
    if "members" not in overrides:
        overrides["members"] = (member(),)
    return replace(base, **overrides)
