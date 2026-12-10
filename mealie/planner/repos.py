from functools import cached_property

from pydantic import UUID4
from sqlalchemy import select
from sqlalchemy.orm import Session

from mealie.db.models._model_base import SqlAlchemyBase
from mealie.db.models.users.users import User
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

    def household_accounts(self) -> set[UUID4]:
        """Ids of the user accounts in this household."""
        return set(self.session.scalars(select(User.id).where(User.household_id == self.household_id)))

    def add_household_members(self) -> None:
        """Every account in the household is a member: adds one, linked to the account, where none is linked yet."""
        linked = {mem.user_id for mem in self.members.get_all() if mem.user_id}
        users = self.session.scalars(select(User).where(User.household_id == self.household_id))
        for user in users:
            if user.id not in linked:
                self.members.create(
                    s.PlannerMemberSave(
                        name=user.full_name or user.username or "",
                        user_id=user.id,
                        group_id=self.group_id,
                        household_id=self.household_id,
                    )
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
