from __future__ import annotations

import datetime
import json
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint, event, orm
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from mealie.db.models._model_base import BaseMixins, SqlAlchemyBase
from mealie.db.models._model_utils.auto_init import auto_init
from mealie.db.models._model_utils.guid import GUID

__all__ = [
    "PlannerTagDimension",
    "PlannerRecipeProfile",
    "PlannerMember",
    "PlannerMemberPreference",
    "PlannerAttendancePattern",
    "PlannerAttendanceException",
    "PlannerEatOutRule",
    "PlannerDayOverride",
    "PlannerMoodPeriod",
    "PlannerConvenienceItem",
    "PlannerPlanDay",
    "PlannerHouseholdSettings",
]

if TYPE_CHECKING:
    from mealie.db.models.household.mealplan import GroupMealPlan
    from mealie.db.models.recipe import RecipeModel

# Every table keys on a GUID `id` (the SqlAlchemyBase convention); the natural keys of the spec
# (tag_id, recipe_id, household_id, ...) are enforced as unique constraints instead.


class JsonText(TypeDecorator):
    """JSON stored as TEXT: Mealie's backup exporter assumes any list/dict value in a dumped row holds dicts."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect) -> str | None:
        return None if value is None else json.dumps(value)

    def process_result_value(self, value: str | None, dialect) -> Any:
        return None if value is None else json.loads(value)


class PlannerDate(TypeDecorator):
    """Date stored as an ISO string: the backup exporter only re-parses date columns it knows by name
    (`date`, `end_date`, ...), so `date_from`, `date_to`, `start_date` and `cooked_on` would restore as strings."""

    impl = String(10)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect) -> str | None:
        return value.isoformat() if isinstance(value, datetime.date) else value

    def process_result_value(self, value: str | None, dialect) -> datetime.date | None:
        return None if value is None else datetime.date.fromisoformat(value)


def _default_effort_by_weekday() -> dict[str, list[str]]:
    return {str(d): ["fast", "normal"] if d < 5 else ["fast", "normal", "elaborate"] for d in range(7)}


def _group_fk() -> Mapped[GUID]:
    return mapped_column(GUID, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True)


def _household_fk() -> Mapped[GUID]:
    return mapped_column(GUID, ForeignKey("households.id", ondelete="CASCADE"), nullable=False, index=True)


class PlannerTagDimension(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_tag_dimension"
    __table_args__ = (UniqueConstraint("tag_id", name="planner_tag_dimension_tag_id_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    tag_id: Mapped[GUID] = mapped_column(GUID, ForeignKey("tags.id", ondelete="CASCADE"), nullable=False)
    dimension: Mapped[str] = mapped_column(String, nullable=False)

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerRecipeProfile(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_recipe_profile"
    __table_args__ = (UniqueConstraint("recipe_id", name="planner_recipe_profile_recipe_id_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    recipe_id: Mapped[GUID] = mapped_column(GUID, ForeignKey("recipes.id", ondelete="CASCADE"), nullable=False)
    effort_override: Mapped[str | None] = mapped_column(String, nullable=True)
    keeps_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    batch_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    recipe: Mapped[RecipeModel] = orm.relationship(
        "RecipeModel", backref=orm.backref("planner_profile", cascade="all, delete-orphan", uselist=False)
    )

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerMember(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_member"

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    name: Mapped[str] = mapped_column(String, nullable=False)
    user_id: Mapped[GUID | None] = mapped_column(GUID, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    portion_factor: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    preferences: Mapped[list[PlannerMemberPreference]] = orm.relationship(
        "PlannerMemberPreference", cascade="all, delete-orphan"
    )
    attendance_patterns: Mapped[list[PlannerAttendancePattern]] = orm.relationship(
        "PlannerAttendancePattern", cascade="all, delete-orphan"
    )
    attendance_exceptions: Mapped[list[PlannerAttendanceException]] = orm.relationship(
        "PlannerAttendanceException", cascade="all, delete-orphan"
    )

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerMemberPreference(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_member_preference"
    __table_args__ = (UniqueConstraint("member_id", "tag_id", name="planner_member_preference_member_tag_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    member_id: Mapped[GUID] = mapped_column(
        GUID, ForeignKey("planner_member.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag_id: Mapped[GUID] = mapped_column(GUID, ForeignKey("tags.id", ondelete="CASCADE"), nullable=False)
    level: Mapped[str] = mapped_column(String, nullable=False)

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerAttendancePattern(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_attendance_pattern"
    __table_args__ = (UniqueConstraint("member_id", "weekday", name="planner_attendance_pattern_member_weekday_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    member_id: Mapped[GUID] = mapped_column(
        GUID, ForeignKey("planner_member.id", ondelete="CASCADE"), nullable=False, index=True
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    home: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerAttendanceException(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_attendance_exception"

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    member_id: Mapped[GUID] = mapped_column(
        GUID, ForeignKey("planner_member.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date_from: Mapped[datetime.date] = mapped_column(PlannerDate, nullable=False)
    date_to: Mapped[datetime.date] = mapped_column(PlannerDate, nullable=False)
    home: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerEatOutRule(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_eat_out_rule"

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    kind: Mapped[str] = mapped_column(String, nullable=False)
    rrule: Mapped[str] = mapped_column(String, nullable=False)
    start_date: Mapped[datetime.date] = mapped_column(PlannerDate, nullable=False)
    end_date: Mapped[datetime.date | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    label: Mapped[str] = mapped_column(String, nullable=False, default="")

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerDayOverride(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_day_override"
    __table_args__ = (UniqueConstraint("household_id", "date", name="planner_day_override_household_date_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    note: Mapped[str] = mapped_column(String, nullable=False, default="")

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerMoodPeriod(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_mood_period"

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    date_from: Mapped[datetime.date] = mapped_column(PlannerDate, nullable=False)
    date_to: Mapped[datetime.date] = mapped_column(PlannerDate, nullable=False)
    mood_tag_ids: Mapped[list[str]] = mapped_column(JsonText, nullable=False, default=list)
    ai_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_ranking: Mapped[list[str] | None] = mapped_column(JsonText, nullable=True)

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerConvenienceItem(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_convenience_item"

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    name: Mapped[str] = mapped_column(String, nullable=False)
    brand: Mapped[str] = mapped_column(String, nullable=False, default="")
    feeds: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerPlanDay(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_plan_day"
    __table_args__ = (UniqueConstraint("household_id", "date", name="planner_plan_day_household_date_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    recipe_id: Mapped[GUID | None] = mapped_column(
        GUID, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    cooked_on: Mapped[datetime.date | None] = mapped_column(PlannerDate, nullable=True)
    portions: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recipe_scale: Mapped[float | None] = mapped_column(Float, nullable=True)
    convenience_item_id: Mapped[GUID | None] = mapped_column(
        GUID, ForeignKey("planner_convenience_item.id", ondelete="SET NULL"), nullable=True, index=True
    )
    convenience_units: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consumed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String, nullable=False, default="generated")
    mealplan_entry_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("group_meal_plans.id", ondelete="SET NULL"), nullable=True, index=True
    )
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    flags: Mapped[list[str]] = mapped_column(JsonText, nullable=False, default=list)

    # SQLite does not enforce ON DELETE, so the backrefs make the ORM null the column when the parent is deleted
    recipe: Mapped[RecipeModel | None] = orm.relationship(
        "RecipeModel", foreign_keys=[recipe_id], backref=orm.backref("planner_plan_days")
    )
    mealplan_entry: Mapped[GroupMealPlan | None] = orm.relationship(
        "GroupMealPlan", foreign_keys=[mealplan_entry_id], backref=orm.backref("planner_plan_days")
    )

    @property
    def note(self) -> str:
        """The day's note lives in its Mealie entry's text."""
        return self.mealplan_entry.text if self.mealplan_entry else ""

    @auto_init()
    def __init__(self, **_) -> None:
        pass


class PlannerHouseholdSettings(SqlAlchemyBase, BaseMixins):
    __tablename__ = "planner_household_settings"
    __table_args__ = (UniqueConstraint("household_id", name="planner_household_settings_household_id_key"),)

    id: Mapped[GUID] = mapped_column(GUID, primary_key=True, default=GUID.generate)
    group_id: Mapped[GUID] = _group_fk()
    household_id: Mapped[GUID] = _household_fk()
    default_horizon_weeks: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    variety_window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    max_batch_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    effort_by_weekday: Mapped[dict[str, list[str]]] = mapped_column(
        JsonText, nullable=False, default=_default_effort_by_weekday
    )
    ai_mood_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shopping_list_id: Mapped[GUID | None] = mapped_column(
        GUID, ForeignKey("shopping_lists.id", ondelete="SET NULL"), nullable=True
    )

    @auto_init()
    def __init__(self, **_) -> None:
        pass


@event.listens_for(orm.Session, "before_flush")
def _lock_days_of_deleted_entries(session: orm.Session, _flush_context, _instances) -> None:
    """A Mealie entry deleted outside the planner locks its plan day as manual, so it is not recreated (spec §5).

    The day's `mealplan_entry_id` is nulled in the same flush, so this is the last moment the link is known.
    The planner detaches its own rows from an entry before deleting it, so they are not caught here.
    """
    from mealie.db.models.household.mealplan import GroupMealPlan

    with session.no_autoflush:
        for obj in list(session.deleted):
            if isinstance(obj, GroupMealPlan):
                for day in obj.planner_plan_days:  # type: ignore[attr-defined]  # backref of PlannerPlanDay
                    if day not in session.deleted:
                        day.locked, day.source = True, "manual"
