from functools import cached_property

from pydantic import UUID4
from sqlalchemy.orm import Session

from mealie.db.models._model_base import SqlAlchemyBase
from mealie.planner import models as m
from mealie.planner import schemas as s
from mealie.repos.repository_generic import GroupRepositoryGeneric, HouseholdRepositoryGeneric
from mealie.schema._mealie import MealieModel

_PK = "id"


class PlannerRepos:
    """Planner repositories scoped to one household (and its group)."""

    def __init__(self, session: Session, group_id: UUID4, household_id: UUID4) -> None:
        self.session = session
        self.group_id = group_id
        self.household_id = household_id

    def _household[Schema: MealieModel, Model: SqlAlchemyBase](
        self, model: type[Model], schema: type[Schema]
    ) -> HouseholdRepositoryGeneric[Schema, Model]:
        return HouseholdRepositoryGeneric(
            self.session, _PK, model, schema, group_id=self.group_id, household_id=self.household_id
        )

    @cached_property
    def settings(self):
        return self._household(m.PlannerHouseholdSettings, s.PlannerHouseholdSettingsOut)

    @cached_property
    def members(self):
        return self._household(m.PlannerMember, s.PlannerMemberOut)

    @cached_property
    def preferences(self):
        return self._household(m.PlannerMemberPreference, s.PlannerMemberPreferenceOut)

    @cached_property
    def pattern(self):
        return self._household(m.PlannerAttendancePattern, s.PlannerAttendancePatternOut)

    @cached_property
    def exceptions(self):
        return self._household(m.PlannerAttendanceException, s.PlannerAttendanceExceptionOut)

    @cached_property
    def rules(self):
        return self._household(m.PlannerEatOutRule, s.PlannerEatOutRuleOut)

    @cached_property
    def overrides(self):
        return self._household(m.PlannerDayOverride, s.PlannerDayOverrideOut)

    @cached_property
    def moods(self):
        return self._household(m.PlannerMoodPeriod, s.PlannerMoodPeriodOut)

    @cached_property
    def convenience(self):
        return self._household(m.PlannerConvenienceItem, s.PlannerConvenienceItemOut)

    @cached_property
    def plan_days(self):
        return self._household(m.PlannerPlanDay, s.PlanDayOut)

    @cached_property
    def tag_dimensions(self):
        return GroupRepositoryGeneric(
            self.session, _PK, m.PlannerTagDimension, s.PlannerTagDimensionOut, group_id=self.group_id
        )

    @cached_property
    def recipe_profiles(self):
        return GroupRepositoryGeneric(
            self.session, _PK, m.PlannerRecipeProfile, s.PlannerRecipeProfileOut, group_id=self.group_id
        )
