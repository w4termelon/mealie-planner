from dataclasses import dataclass, field
from datetime import date
from typing import Literal
from uuid import UUID

_Date = date  # PlanDay.date shadows the type inside the class body

DayKind = Literal["cook", "leftovers", "convenience", "eat_out", "takeout", "delivery", "nobody_home", "no_match"]
DayClass = Literal["nobody_home", "eat_out", "takeout", "delivery", "lazy", "cook", "normal"]
Effort = Literal["fast", "normal", "elaborate"]
PrefLevel = Literal["love", "like", "dislike", "never"]
Dimension = Literal["cuisine", "mood", "flavor"]


@dataclass(frozen=True)
class Member:
    id: UUID
    portion_factor: float
    user_id: UUID | None


@dataclass(frozen=True)
class AttendanceException:
    member_id: UUID
    date_from: date
    date_to: date
    home: bool


@dataclass(frozen=True)
class EatOutRule:
    kind: Literal["eat_out", "takeout", "delivery"]
    rrule: str
    start_date: date
    end_date: date | None
    label: str


@dataclass(frozen=True)
class MoodPeriod:
    date_from: date
    date_to: date
    mood_tag_ids: frozenset[UUID]
    ai_ranking: tuple[UUID, ...] | None


@dataclass(frozen=True)
class RecipeCandidate:
    id: UUID
    name: str
    tag_ids: frozenset[UUID]
    total_time_seconds: int | None
    prep_time_seconds: int | None
    servings: float
    rating: float | None
    favorited_by: frozenset[UUID]
    last_made: date | None
    keeps_days: int = 3
    batch_friendly: bool = True
    effort_override: Effort | None = None


@dataclass(frozen=True)
class ConvenienceItem:
    id: UUID
    name: str
    feeds: float
    stock: int


@dataclass(frozen=True)
class Filters:
    tags: dict[Dimension, frozenset[UUID]] = field(default_factory=dict)
    efforts: frozenset[Effort] = frozenset()
    favorites_of: frozenset[UUID] = frozenset()


def _default_effort_by_weekday() -> dict[int, frozenset[Effort]]:
    weekday: frozenset[Effort] = frozenset({"fast", "normal"})
    weekend: frozenset[Effort] = frozenset({"fast", "normal", "elaborate"})
    return {**dict.fromkeys(range(5), weekday), 5: weekend, 6: weekend}


@dataclass(frozen=True)
class EngineSettings:
    variety_window_days: int = 14
    max_batch_days: int = 3
    effort_by_weekday: dict[int, frozenset[Effort]] = field(default_factory=_default_effort_by_weekday)


@dataclass
class PlanDay:
    date: date
    kind: DayKind
    portions: float
    recipe_id: UUID | None = None
    cooked_on: _Date | None = None
    recipe_scale: float | None = None
    convenience_item_id: UUID | None = None
    convenience_units: int = 0
    locked: bool = False
    flags: frozenset[str] = frozenset()


@dataclass(frozen=True)
class PlanInput:
    start: date
    end: date
    members: tuple[Member, ...]
    pattern: dict[tuple[UUID, int], bool]
    exceptions: tuple[AttendanceException, ...]
    rules: tuple[EatOutRule, ...]
    overrides: dict[date, Literal["lazy", "eat_out", "takeout", "delivery", "cook"]]
    moods: tuple[MoodPeriod, ...]
    recipes: tuple[RecipeCandidate, ...]
    preferences: dict[UUID, dict[UUID, PrefLevel]]
    convenience: tuple[ConvenienceItem, ...]
    settings: EngineSettings
    locked: dict[date, PlanDay]
    history: dict[UUID, tuple[date, ...]]
    filters: Filters | None
    seed: int
    tag_dimension: dict[UUID, Dimension] = field(default_factory=dict)
    # leftovers of a batch cooked before `start`: they cover their day unless it is no longer a food day
    carry: dict[date, PlanDay] = field(default_factory=dict)
