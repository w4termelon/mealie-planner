import random
from collections import defaultdict
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from mealie.db.models.household import GroupMealPlan
from mealie.db.models.recipe.recipe import RecipeModel
from mealie.planner.engine import generate as run_engine
from mealie.planner.engine.classify import members_home, rule_dates
from mealie.planner.engine.recipes import eligible, matches_filters, score
from mealie.planner.engine.types import PlanDay, PlanInput
from mealie.planner.models import PlannerPlanDay
from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import PlanDayOut, PlannerFilters
from mealie.planner.services.loader import is_orphan, load_input, load_recipes, plan_rows, to_filters
from mealie.planner.services.today import planner_today
from mealie.repos.repository_factory import AllRepositories
from mealie.schema.meal_plan.new_meal import PlanEntryType
from mealie.schema.recipe.recipe import RecipeSummary
from mealie.schema.response.responses import ErrorResponse
from mealie.schema.smart_planner.smart_planner import SEED_LIMIT
from mealie.schema.user.user import PrivateUser

NO_MEMBERS = "smart-planner.no-members"

_FIXED_TITLES = {"eat_out": "Eat out", "takeout": "Takeout", "no_match": "Planner: no matching recipe"}
_LEFTOVERS = "Leftovers: "
_BUY = "Buy convenience food"


def _title(kind: str, recipe_name: str, item_name: str | None, label: str) -> str:
    """The Mealie entry title of a plan day (spec §4); cook entries link the recipe and need none."""
    if kind == "leftovers":
        return _LEFTOVERS + recipe_name
    if kind == "convenience":
        return item_name or _BUY
    if kind in ("eat_out", "takeout"):
        return f"{_FIXED_TITLES[kind]}: {label}" if label else _FIXED_TITLES[kind]
    return _FIXED_TITLES.get(kind, "")


def _is_planner_title(row: PlannerPlanDay, title: str, items: dict[UUID, str]) -> bool:
    """Whether `title` is one the planner wrote for this day. Recipe, item, rule and override names can change
    after the entry was written, so only the fixed part of the title is compared."""
    if row.kind == "leftovers":
        return title.startswith(_LEFTOVERS)
    if row.kind == "convenience":
        item_gone = row.convenience_item_id is not None and row.convenience_item_id not in items
        return item_gone or title == _BUY or title in items.values()
    if row.kind in ("eat_out", "takeout"):
        base = _FIXED_TITLES[row.kind]
        return title == base or title.startswith(f"{base}: ")
    return title == _FIXED_TITLES.get(row.kind, "")


class PlanService:
    def __init__(self, prepos: PlannerRepos, repos: AllRepositories, user: PrivateUser) -> None:
        self.prepos = prepos
        self.repos = repos
        self.user = user
        self.session = prepos.session

    # reads
    def get(self, start: date, end: date) -> list[PlanDayOut]:
        stmt = (
            select(PlannerPlanDay)
            .where(
                PlannerPlanDay.household_id == self.prepos.household_id,
                PlannerPlanDay.date >= start,
                PlannerPlanDay.date <= end,
            )
            .order_by(PlannerPlanDay.date)
            .options(*PlanDayOut.loader_options())
        )
        return [PlanDayOut.model_validate(row) for row in self.session.scalars(stmt)]

    def _summaries(self, ids: list[UUID]) -> list[RecipeSummary]:
        stmt = select(RecipeModel).where(RecipeModel.id.in_(ids)).options(*RecipeSummary.loader_options())
        by_id = {r.id: r for r in self.session.scalars(stmt)}
        return [RecipeSummary.model_validate(by_id[i]) for i in ids if i in by_id]

    def search(self, filters: PlannerFilters) -> list[RecipeSummary]:
        f = to_filters(self.prepos, filters)
        hits = sorted((r for r in load_recipes(self.prepos) if matches_filters(r, f, {})), key=lambda r: r.name)
        return self._summaries([r.id for r in hits])

    def suggestions(self, day: date, filters: PlannerFilters | None, limit: int = 20) -> list[RecipeSummary]:
        """Recipes for `day` that pass the engine's hard filters, best score first."""
        inp = load_input(self.prepos, self.repos, day, day, filters, 0)
        history: dict[UUID, list[date]] = defaultdict(list, {k: list(v) for k, v in inp.history.items()})
        for r in inp.recipes:
            if r.last_made:
                history[r.id].append(r.last_made)
        after = day + timedelta(days=inp.settings.variety_window_days)
        for row in plan_rows(self.prepos, day + timedelta(days=1), after):
            if row.kind == "cook" and row.recipe_id:
                history[row.recipe_id].append(row.date)

        people = frozenset(mem.id for mem in members_home(day, inp))
        cands = [r for r in inp.recipes if eligible(r, day, [day], people, inp, history, inp.tag_dimension)]
        ranked = sorted(cands, key=lambda r: (-score(r, day, people, inp), r.name))[:limit]
        return self._summaries([r.id for r in ranked])

    # writes
    def generate(self, start: date, end: date, filters: PlannerFilters | None, seed: int | None) -> list[PlanDayOut]:
        if not any(mem.active for mem in self.prepos.members.get_all()):
            raise HTTPException(422, detail=ErrorResponse.respond(message=NO_MEMBERS))
        self._run(start, end, filters, random.randrange(SEED_LIMIT) if seed is None else seed)
        return self.get(start, end)

    def shuffle(self, start: date, end: date) -> list[PlanDayOut]:
        return self.generate(start, end, None, None)

    def recalculate_from(self, day: date) -> None:
        """Re-plans unlocked days from `day` (or today, if later) to the end of the stored plan."""
        start = max(day, planner_today())
        rows = plan_rows(self.prepos, start, date.max)
        if rows:
            self._run(start, rows[-1].date, None, rows[0].seed)  # same seed: unchanged inputs give the same days

    def patch_day(self, day: date, recipe_id: UUID | None, locked: bool | None, note: str | None) -> PlanDayOut:
        row = next(iter(plan_rows(self.prepos, day, day)), None)
        if row is None:
            raise HTTPException(404, detail=ErrorResponse.respond(message="Not found."))
        if recipe_id is not None:  # the user's pick: a locked, manual cook day
            if recipe_id not in {r.id for r in load_recipes(self.prepos)}:
                raise HTTPException(404, detail=ErrorResponse.respond(message="Recipe not found."))
            row.kind, row.recipe_id, row.cooked_on, row.source, row.locked = "cook", recipe_id, None, "manual", True
            row.convenience_item_id, row.convenience_units = None, 0
            row.recipe_scale = row.recipe_scale or 1.0
            entry = row.mealplan_entry or self._new_entry(day)
            entry.recipe_id, entry.title, entry.recipe_scale = recipe_id, "", row.recipe_scale
            row.mealplan_entry = entry
        if note is not None:
            if row.mealplan_entry is None:
                raise HTTPException(422, detail=ErrorResponse.respond(message="This day has no meal plan entry."))
            row.mealplan_entry.text = note
        if locked is not None:
            row.locked = locked
        self._commit()
        if recipe_id is not None:
            self.recalculate_from(day)  # leftovers and scale follow the new recipe
        return self.get(day, day)[0]

    # internals
    def _commit(self) -> None:
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def _new_entry(self, day: date) -> GroupMealPlan:
        entry = GroupMealPlan(
            session=self.session,
            date=day,
            entry_type=PlanEntryType.dinner.value,
            title="",
            text="",
            group_id=self.prepos.group_id,
            user_id=self.user.id,
            recipe_scale=1.0,
            position=self.repos.meals._insert_position(day, None, PlanEntryType.dinner.value),
        )
        self.session.add(entry)
        return entry

    def _labels(self, inp: PlanInput) -> dict[date, str]:
        """Rule label or override note per date, for eat-out and takeout titles (later rule wins, as in the engine)."""
        out: dict[date, str] = {}
        for rule in inp.rules:
            out.update(dict.fromkeys(rule_dates(rule, inp.start, inp.end), rule.label))
        out.update({o.date: o.note for o in self.prepos.overrides.get_all() if inp.start <= o.date <= inp.end})
        return out

    def _sync_drift(self, rows: list[PlannerPlanDay], items: dict[UUID, str]) -> None:
        """Mirror edits made in Mealie's own planner: an edited or deleted entry locks its day as manual."""
        for row in rows:
            if is_orphan(row):
                row.locked = False
                continue
            if row.locked or row.kind == "nobody_home":
                continue
            entry = row.mealplan_entry
            if entry is None or entry.date != row.date:  # deleted (or moved away): not recreated
                row.locked, row.source, row.mealplan_entry = True, "manual", None
                continue
            expected_recipe = row.recipe_id if row.kind == "cook" else None
            if entry.recipe_id is not None and entry.recipe_id != expected_recipe:
                row.kind, row.recipe_id, row.cooked_on = "cook", entry.recipe_id, None
                row.recipe_scale, row.convenience_item_id, row.convenience_units = entry.recipe_scale, None, 0
                row.locked, row.source = True, "manual"
            elif entry.recipe_id != expected_recipe or not _is_planner_title(row, entry.title, items):
                row.locked, row.source = True, "manual"

    def _run(self, start: date, end: date, filters: PlannerFilters | None, seed: int) -> None:
        try:
            items = {c.id: c.name for c in self.prepos.convenience.get_all()}
            rows = plan_rows(self.prepos, start, end)
            self._sync_drift(rows, items)
            self.session.flush()

            inp = load_input(self.prepos, self.repos, start, end, filters, seed)
            days = run_engine(inp)
            labels = self._labels(inp)

            stored = {row.date: row for row in rows}
            kept = {d.date for d in days if d.locked}  # the engine re-plans locked days it can't honour
            for row in rows:
                if row.date not in kept:
                    if row.mealplan_entry is not None:
                        self.session.delete(row.mealplan_entry)
                    self.session.delete(row)
            self.session.flush()  # free the (household, date) keys and entry positions before inserting

            names = {r.id: r.name for r in inp.recipes}
            for d in days:
                if d.locked:
                    self._refresh_locked(stored[d.date], d)
                else:
                    self._add_day(d, seed, names, items, labels)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def _refresh_locked(self, row: PlannerPlanDay, d: PlanDay) -> None:
        """A locked cook day keeps its recipe, but portions and scale follow the new coverage."""
        if row.kind != "cook":
            return
        row.portions, row.recipe_scale, row.flags = d.portions, d.recipe_scale, sorted(d.flags)
        if row.mealplan_entry is not None and d.recipe_scale:
            row.mealplan_entry.recipe_scale = d.recipe_scale

    def _add_day(
        self, d: PlanDay, seed: int, names: dict[UUID, str], items: dict[UUID, str], labels: dict[date, str]
    ) -> None:
        row = PlannerPlanDay(
            session=self.session,
            group_id=self.prepos.group_id,
            household_id=self.prepos.household_id,
            date=d.date,
            kind=d.kind,
            recipe_id=d.recipe_id,
            cooked_on=d.cooked_on,
            portions=d.portions,
            recipe_scale=d.recipe_scale,
            convenience_item_id=d.convenience_item_id,
            convenience_units=d.convenience_units,
            locked=False,
            source="generated",
            seed=seed,
            flags=sorted(d.flags),
        )
        if d.kind != "nobody_home":
            entry = self._new_entry(d.date)
            if d.kind == "cook":
                entry.recipe_id, entry.recipe_scale = d.recipe_id, d.recipe_scale or 1.0
            else:
                item = items.get(d.convenience_item_id) if d.convenience_item_id else None
                entry.title = _title(
                    d.kind, names.get(d.recipe_id, "") if d.recipe_id else "", item, labels.get(d.date, "")
                )
            row.mealplan_entry = entry
        self.session.add(row)
