import datetime
from typing import Literal

from dateutil.rrule import DAILY, MONTHLY, WEEKLY, YEARLY, rrulestr
from pydantic import UUID4, ConfigDict, Field, field_serializer, field_validator, model_validator
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.interfaces import LoaderOption

from mealie.planner.engine.types import DayKind, Dimension, Effort, PrefLevel
from mealie.planner.models import PlannerPlanDay
from mealie.schema._mealie import MealieModel, MealieOutModel
from mealie.schema.recipe.recipe import RecipeSummary

RuleKind = Literal["eat_out", "takeout", "delivery"]
OverrideKind = Literal["lazy", "eat_out", "takeout", "delivery", "cook"]
PlanSource = Literal["generated", "manual"]

_FROM_ATTRS = ConfigDict(from_attributes=True)

MAX_KEEPS_DAYS = 30


def _default_effort_by_weekday() -> dict[str, list[Effort]]:
    return {str(d): ["fast", "normal"] if d < 5 else ["fast", "normal", "elaborate"] for d in range(7)}


class _Scope(MealieModel):
    group_id: UUID4


class _HouseholdScope(_Scope):
    household_id: UUID4


# Tag dimension (group scoped)
class PlannerTagDimensionCreate(MealieModel):
    tag_id: UUID4
    dimension: Dimension


class PlannerTagDimensionSave(PlannerTagDimensionCreate, _Scope):
    pass


class PlannerTagDimensionOut(PlannerTagDimensionSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Recipe profile (group scoped)
class PlannerRecipeProfileCreate(MealieModel):
    recipe_id: UUID4
    effort_override: Effort | None = None
    keeps_days: int = Field(3, ge=1, le=MAX_KEEPS_DAYS)
    batch_friendly: bool = True


class PlannerRecipeProfileSave(PlannerRecipeProfileCreate, _Scope):
    pass


class PlannerRecipeProfileOut(PlannerRecipeProfileSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Member
class PlannerMemberCreate(MealieModel):
    name: str
    user_id: UUID4 | None = None
    portion_factor: float = Field(1.0, ge=0, le=10)
    active: bool = True


class PlannerPreferenceItem(MealieModel):
    tag_id: UUID4
    level: PrefLevel


class PlannerMemberSave(PlannerMemberCreate, _HouseholdScope):
    pass


class PlannerMemberOut(PlannerMemberSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


class PlannerMemberDetail(PlannerMemberOut):
    preferences: list[PlannerPreferenceItem] = []


# Member preference
class PlannerMemberPreferenceCreate(MealieModel):
    member_id: UUID4
    tag_id: UUID4
    level: PrefLevel


class PlannerMemberPreferenceSave(PlannerMemberPreferenceCreate, _HouseholdScope):
    pass


class PlannerMemberPreferenceOut(PlannerMemberPreferenceSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Attendance pattern
class PlannerAttendancePatternCreate(MealieModel):
    member_id: UUID4
    weekday: int = Field(ge=0, le=6)
    home: bool = True


class PlannerAttendancePatternSave(PlannerAttendancePatternCreate, _HouseholdScope):
    pass


class PlannerAttendancePatternOut(PlannerAttendancePatternSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Attendance exception
class PlannerAttendanceExceptionCreate(MealieModel):
    member_id: UUID4
    date_from: datetime.date
    date_to: datetime.date
    home: bool = False

    @model_validator(mode="after")
    def _ordered(self):
        if self.date_to < self.date_from:
            raise ValueError("date_to must not be before date_from")
        return self


class PlannerAttendanceExceptionSave(PlannerAttendanceExceptionCreate, _HouseholdScope):
    pass


class PlannerAttendanceExceptionOut(PlannerAttendanceExceptionSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Eat-out rule
class PlannerEatOutRuleCreate(MealieModel):
    kind: RuleKind
    rrule: str
    start_date: datetime.date
    end_date: datetime.date | None = None
    active: bool = True
    label: str = ""

    @model_validator(mode="after")
    def _valid_rrule(self):
        # naive dtstart, as the engine uses: rejects UNTIL=...Z, which would fail every preview and plan run
        try:
            rr = rrulestr(self.rrule, dtstart=datetime.datetime.combine(self.start_date, datetime.time.min))
        except Exception as e:
            raise ValueError(f"invalid rrule: {e}") from e
        # sub-daily frequencies would make every preview and plan run iterate millions of occurrences
        if getattr(rr, "_freq", None) not in (DAILY, WEEKLY, MONTHLY, YEARLY):
            raise ValueError("rrule frequency must be DAILY, WEEKLY, MONTHLY or YEARLY")
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class PlannerEatOutRuleSave(PlannerEatOutRuleCreate, _HouseholdScope):
    pass


class PlannerEatOutRuleOut(PlannerEatOutRuleSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Day override
class PlannerDayOverrideCreate(MealieModel):
    date: datetime.date
    kind: OverrideKind
    note: str = ""


class PlannerDayOverrideSave(PlannerDayOverrideCreate, _HouseholdScope):
    pass


class PlannerDayOverrideOut(PlannerDayOverrideSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Mood period
class PlannerMoodPeriodCreate(MealieModel):
    date_from: datetime.date
    date_to: datetime.date
    mood_tag_ids: list[UUID4] = []
    ai_prompt: str | None = None

    @model_validator(mode="after")
    def _ordered(self):
        if self.date_to < self.date_from:
            raise ValueError("date_to must not be before date_from")
        return self


class PlannerMoodPeriodSave(PlannerMoodPeriodCreate, _HouseholdScope):
    ai_ranking: list[UUID4] | None = None

    @field_serializer("mood_tag_ids", "ai_ranking")
    def _ids_as_str(self, ids: list[UUID4] | None) -> list[str] | None:
        # stored in JSON columns, which can't hold UUID objects
        return None if ids is None else [str(i) for i in ids]


class PlannerMoodPeriodOut(PlannerMoodPeriodSave, MealieOutModel):
    id: UUID4
    ai_fallback: bool = False  # set on create/update: the AI was meant to rank but mood tags are used instead
    model_config = _FROM_ATTRS


# Convenience item
class PlannerConvenienceItemCreate(MealieModel):
    name: str
    brand: str = ""
    feeds: float = Field(1.0, gt=0)
    stock: int = Field(0, ge=0)
    min_stock: int = Field(0, ge=0)


class PlannerConvenienceAdjust(MealieModel):
    delta: int


class PlannerConvenienceItemSave(PlannerConvenienceItemCreate, _HouseholdScope):
    pass


class PlannerConvenienceItemOut(PlannerConvenienceItemSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


# Plan day
class PlanDayCreate(MealieModel):
    date: datetime.date
    kind: DayKind
    recipe_id: UUID4 | None = None
    cooked_on: datetime.date | None = None
    portions: float = 0.0
    recipe_scale: float | None = None
    convenience_item_id: UUID4 | None = None
    convenience_units: int = 0
    consumed: bool = False
    locked: bool = False
    source: PlanSource = "generated"
    mealplan_entry_id: int | None = None
    seed: int = 0
    flags: list[str] = []


class PlanDaySave(PlanDayCreate, _HouseholdScope):
    pass


class PlanDayOut(PlanDaySave, MealieOutModel):
    id: UUID4
    recipe: RecipeSummary | None = None
    note: str = ""
    # filled on read for the calendar: names of the active members home, the convenience item's name, and the
    # eat-out/takeout rule label or override note
    members_home: list[str] = Field(default_factory=list)
    convenience_item_name: str | None = None
    label: str = ""
    model_config = _FROM_ATTRS

    @classmethod
    def loader_options(cls) -> list[LoaderOption]:
        return [
            selectinload(PlannerPlanDay.recipe).options(*RecipeSummary.loader_options()),
            selectinload(PlannerPlanDay.mealplan_entry),
        ]


# Household settings
class PlannerHouseholdSettingsCreate(MealieModel):
    default_horizon_weeks: int = Field(4, ge=1, le=52)
    variety_window_days: int = Field(14, ge=0, le=365)
    max_batch_days: int = Field(3, ge=1, le=14)
    effort_by_weekday: dict[str, list[Effort]] = Field(default_factory=_default_effort_by_weekday)
    ai_mood_enabled: bool = False
    shopping_list_id: UUID4 | None = None

    @field_validator("effort_by_weekday")
    @classmethod
    def _weekday_keys(cls, value: dict[str, list[Effort]]) -> dict[str, list[Effort]]:
        if not set(value) <= {str(d) for d in range(7)}:
            raise ValueError('effort_by_weekday keys must be weekdays "0" (Monday) to "6"')
        return value


class PlannerHouseholdSettingsSave(PlannerHouseholdSettingsCreate, _HouseholdScope):
    pass


class PlannerHouseholdSettingsOut(PlannerHouseholdSettingsSave, MealieOutModel):
    id: UUID4
    model_config = _FROM_ATTRS


class PlannerFilters(MealieModel):
    cuisine: list[UUID4] = []
    mood: list[UUID4] = []
    flavor: list[UUID4] = []
    efforts: list[Effort] = []
    favorites_only: bool = False
