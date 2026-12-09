"""Smart planner request schemas, plus re-exports of `mealie.planner.schemas` so the TypeScript
generator (which only scans `mealie/schema/*`) emits `frontend/app/lib/api/types/smart-planner.ts`."""

import datetime

from pydantic import UUID4, Field, model_validator

from mealie.planner.schemas import (
    PlanDayOut,
    PlannerAttendanceExceptionCreate,
    PlannerAttendanceExceptionOut,
    PlannerAttendancePatternCreate,
    PlannerAttendancePatternOut,
    PlannerConvenienceAdjust,
    PlannerConvenienceItemCreate,
    PlannerConvenienceItemOut,
    PlannerDayOverrideCreate,
    PlannerDayOverrideOut,
    PlannerEatOutRuleCreate,
    PlannerEatOutRuleOut,
    PlannerFilters,
    PlannerHouseholdSettingsCreate,
    PlannerHouseholdSettingsOut,
    PlannerMemberCreate,
    PlannerMemberDetail,
    PlannerMemberOut,
    PlannerMoodPeriodCreate,
    PlannerMoodPeriodOut,
    PlannerPreferenceItem,
    PlannerRecipeProfileCreate,
    PlannerRecipeProfileOut,
    PlannerTagDimensionCreate,
    PlannerTagDimensionOut,
)
from mealie.schema._mealie import MealieModel

__all__ = [
    "PlanDayOut",
    "PlanDayPatch",
    "PlanGenerateRequest",
    "PlanRange",
    "PlannerAttendanceExceptionCreate",
    "PlannerAttendanceExceptionOut",
    "PlannerAttendancePatternCreate",
    "PlannerAttendancePatternOut",
    "PlannerConvenienceAdjust",
    "PlannerConvenienceItemCreate",
    "PlannerConvenienceItemOut",
    "PlannerDayOverrideCreate",
    "PlannerDayOverrideOut",
    "PlannerEatOutRuleCreate",
    "PlannerEatOutRuleOut",
    "PlannerFilters",
    "PlannerHouseholdSettingsCreate",
    "PlannerHouseholdSettingsOut",
    "PlannerMemberCreate",
    "PlannerMemberDetail",
    "PlannerMemberOut",
    "PlannerMoodPeriodCreate",
    "PlannerMoodPeriodOut",
    "PlannerPreferenceItem",
    "PlannerRecipeProfileCreate",
    "PlannerRecipeProfileOut",
    "PlannerTagDimensionCreate",
    "PlannerTagDimensionOut",
]

MAX_PLAN_DAYS = 366
SEED_LIMIT = 2**31  # planner_plan_day.seed is a 32-bit integer column


def check_range(start: datetime.date, end: datetime.date) -> None:
    if end < start:
        raise ValueError("`to` must not be before `from`")
    if (end - start).days + 1 > MAX_PLAN_DAYS:
        raise ValueError(f"a plan covers at most {MAX_PLAN_DAYS} days")


class PlanRange(MealieModel):
    start: datetime.date = Field(alias="from")
    end: datetime.date = Field(alias="to")

    @model_validator(mode="after")
    def _valid_range(self):
        check_range(self.start, self.end)
        return self


class PlanGenerateRequest(PlanRange):
    filters: PlannerFilters | None = None
    seed: int | None = Field(None, ge=0, lt=SEED_LIMIT)


class PlanDayPatch(MealieModel):
    """Fields left out (null) stay unchanged. A new recipe makes the day a locked, manual cook day."""

    recipe_id: UUID4 | None = None
    locked: bool | None = None
    note: str | None = None
