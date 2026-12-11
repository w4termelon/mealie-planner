import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from mealie.core.root_logger import get_logger
from mealie.db.models.household import GroupMealPlan
from mealie.db.models.recipe.recipe import RecipeModel
from mealie.planner.engine import generate as run_engine
from mealie.planner.engine.classify import members_home, rule_dates
from mealie.planner.engine.recipes import eligible, matches_filters, score
from mealie.planner.engine.types import PlanDay, PlanInput
from mealie.planner.lang import all_planner_translators, planner_translator
from mealie.planner.models import PlannerPlanDay
from mealie.planner.repos import PlannerRepos
from mealie.planner.schemas import MAX_KEEPS_DAYS, PlanDayOut, PlannerFilters
from mealie.planner.services.loader import (
    is_orphan,
    load_household,
    load_input,
    load_recipes,
    plan_rows,
    to_filters,
)
from mealie.planner.services.today import planner_today
from mealie.repos.repository_factory import AllRepositories
from mealie.schema.meal_plan.new_meal import PlanEntryType
from mealie.schema.recipe.recipe import RecipeSummary
from mealie.schema.response.responses import ErrorResponse
from mealie.schema.smart_planner.smart_planner import SEED_LIMIT
from mealie.schema.user.user import PrivateUser

NO_MEMBERS = "smart-planner.no-members"

_TITLE = "entry-title."
_AWAY = ("eat_out", "takeout", "delivery")


def _title(t: Callable[..., str], kind: str, recipe_name: str, item_name: str | None, label: str) -> str:
    """The Mealie entry title of a plan day in the user's language (spec §4); cook entries link the recipe and need
    none."""
    if kind == "leftovers":
        return t(_TITLE + kind, recipe=recipe_name)
    if kind == "convenience":
        return item_name or t(_TITLE + kind)
    if kind in ("eat_out", "takeout", "delivery"):
        return f"{t(_TITLE + kind)}: {label}" if label else t(_TITLE + kind)
    return t(_TITLE + kind) if kind == "no_match" else ""


def _is_planner_title(row: PlannerPlanDay, title: str, items: dict[UUID, str]) -> bool:
    """Whether `title` is one the planner wrote for this day, in any language. Recipe, item, rule and override names
    can change after the entry was written, so only the fixed part of the title is compared."""
    if row.kind == "convenience":
        item_gone = row.convenience_item_id is not None and row.convenience_item_id not in items
        if item_gone or title in items.values():
            return True
    if row.kind not in ("leftovers", "convenience", "eat_out", "takeout", "delivery", "no_match"):
        return title == ""
    # German takeout entries were titled "Essen bestellen" before delivery took that name, so an away-from-home day
    # accepts the titles of all three away kinds
    kinds = _AWAY if row.kind in _AWAY else (row.kind,)
    for translator in all_planner_translators():
        for kind in kinds:
            fixed = translator.t(_TITLE + kind, recipe="")  # "Leftovers: " keeps only its prefix
            if title == fixed or title.startswith(fixed if kind == "leftovers" else f"{fixed}: "):
                return True
    return False


class PlanService:
    def __init__(self, prepos: PlannerRepos, repos: AllRepositories, user: PrivateUser, locale: str = "en-US") -> None:
        self.prepos = prepos
        self.repos = repos
        self.user = user
        self.t: Callable[..., str] = planner_translator(locale).t  # entry titles are written in the user's language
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
        rows = list(self.session.scalars(stmt))
        if not rows:
            return []
        household = load_household(self.prepos, start, end)
        names = {mem.id: mem.name for mem in self.prepos.members.get_all()}
        items = {c.id: c.name for c in self.prepos.convenience.get_all()}
        labels = self._labels(household)
        return [
            PlanDayOut.model_validate(row).model_copy(
                update={
                    "members_home": [names[mem.id] for mem in members_home(row.date, household)],
                    "convenience_item_name": items.get(row.convenience_item_id) if row.convenience_item_id else None,
                    "label": labels.get(row.date, "") if row.kind in ("eat_out", "takeout", "delivery") else "",
                }
            )
            for row in rows
        ]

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
    def _has_members(self) -> bool:
        return any(mem.active for mem in self.prepos.members.get_all())

    def generate(self, start: date, end: date, filters: PlannerFilters | None, seed: int | None) -> list[PlanDayOut]:
        """Plans `start`..`end`; days before today are history and are never rewritten (Ruling 26)."""
        if not self._has_members():
            raise HTTPException(422, detail=ErrorResponse.respond(message=NO_MEMBERS))
        first = max(start, planner_today())
        if first <= end:
            until = self._batch_tail(first, end)
            self._run([(first, until, random.randrange(SEED_LIMIT) if seed is None else seed)], filters)
        return self.get(start, end)

    def _batch_tail(self, start: date, end: date) -> date:
        """The last stored unlocked leftovers day after `end` of a batch cooked within `start`..`end`, else `end`.

        Those leftovers follow their cook day, so a range that ends mid-batch is re-planned through the batch.
        """
        until = prev = end
        for row in plan_rows(self.prepos, end + timedelta(days=1), end + timedelta(days=MAX_KEEPS_DAYS)):
            if row.date != prev + timedelta(days=1):
                break
            prev = row.date
            if row.kind == "leftovers" and not row.locked and row.cooked_on and start <= row.cooked_on <= end:
                until = row.date
            elif row.kind not in ("eat_out", "takeout", "delivery", "nobody_home"):
                break
        return until

    def shuffle(self, start: date, end: date) -> list[PlanDayOut]:
        return self.generate(start, end, None, None)

    def recalculate_from(self, day: date) -> None:
        """Re-plans the stored plan days from `day` (or today, if later); dates without a stored day stay unplanned.

        Each run of consecutive stored dates from one generation (same seed) is planned on its own with that
        seed, so leftovers never reach into a gap. A start on a leftovers day whose cook day is not past moves
        back to the cook day. Without active members nothing changes (generate refuses too).
        """
        today = planner_today()
        start = max(day, today)
        first = next(iter(plan_rows(self.prepos, start, start)), None)
        if first and first.kind == "leftovers" and first.cooked_on and first.cooked_on >= today:
            start = first.cooked_on  # re-plan the whole batch, or its cook day would keep the full scale
        rows = plan_rows(self.prepos, start, date.max)
        if not rows or not self._has_members():
            return
        segments: list[tuple[date, date, int]] = []
        for row in rows:
            if segments and row.date == segments[-1][1] + timedelta(days=1) and row.seed == segments[-1][2]:
                segments[-1] = (segments[-1][0], row.date, segments[-1][2])
            else:
                segments.append((row.date, row.date, row.seed))
        self._run(segments, None)

    def replan_batch(self, start: date, through: date) -> None:
        """Re-plans the batch from `start` (or today, if later) through `through`, then on up to the next cook or
        locked day; it never leaves the run of stored days from one generation. Later days stay as they are."""
        rows = plan_rows(self.prepos, max(start, planner_today()), date.max)
        if not rows or rows[0].date > through or not self._has_members():
            return
        last = rows[0]
        for row in rows[1:]:
            if row.date != last.date + timedelta(days=1) or row.seed != rows[0].seed:
                break
            if row.date > through and (row.kind == "cook" or row.locked):
                break
            last = row
        self._run([(rows[0].date, last.date, rows[0].seed)], None)

    def recalculate_quietly(self, day: date, through: date | None = None) -> None:
        """Recalculation after a write that is already saved: a failure is logged, never raised (Ruling 13).

        With `through`, only the batch from `day` is re-planned (see replan_batch), else the plan from `day` on.
        """
        try:
            if through is None:
                self.recalculate_from(day)
            else:
                self.replan_batch(day, through)
        except Exception:
            self.session.rollback()  # an aborted transaction (Postgres) would fail the caller's next read
            get_logger().exception("smart planner: recalculation from %s failed", day)

    def patch_day(self, day: date, recipe_id: UUID | None, locked: bool | None, note: str | None) -> PlanDayOut:
        row = next(iter(plan_rows(self.prepos, day, day)), None)
        if row is None:
            if recipe_id is None:
                raise HTTPException(404, detail=ErrorResponse.respond(message="Not found."))
            # a recipe added to an unplanned date (Ruling 29): its own seed keeps it out of neighbouring runs
            row = PlannerPlanDay(
                session=self.session,
                group_id=self.prepos.group_id,
                household_id=self.prepos.household_id,
                date=day,
                kind="cook",
                seed=random.randrange(SEED_LIMIT),
            )
            self.session.add(row)
        replan = False
        batch_start = row.cooked_on if row.kind == "leftovers" and row.cooked_on else day
        through: date | None = None  # a swap re-plans only its batch (Ruling 27)
        if recipe_id is not None:  # the user's pick: a locked, manual cook day
            recipe = next((r for r in load_recipes(self.prepos) if r.id == recipe_id), None)
            if recipe is None:
                raise HTTPException(404, detail=ErrorResponse.respond(message="Recipe not found."))
            # the old batch's last day, and the last day the new recipe could cover (its shelf life)
            old = [r.date for r in plan_rows(self.prepos, day, date.max) if r.cooked_on == batch_start]
            keeps = recipe.keeps_days - 1 if recipe.batch_friendly else 0
            through = max([day + timedelta(days=keeps), *old])
            row.kind, row.recipe_id, row.cooked_on, row.source, row.locked = "cook", recipe_id, None, "manual", True
            row.convenience_item_id, row.convenience_units = None, 0
            row.recipe_scale = row.recipe_scale or 1.0
            entry = self._own_entry(row) or self._new_entry(day)
            entry.recipe_id, entry.title, entry.recipe_scale = recipe_id, "", row.recipe_scale
            row.mealplan_entry = entry
            replan = True
        if note is not None and note != row.note:
            # the note lives in the entry, which only a locked day keeps (Ruling 14); explicit `locked` wins (Ruling 25)
            entry = self._own_entry(row) or self._new_entry(day)
            if entry.recipe_id is None and entry.title in ("", entry.text):
                # Mealie needs a recipe or a title on every entry, so a note-only entry shows its note as the title
                entry.title = note
            entry.text, row.mealplan_entry = note, entry
            if not entry.recipe_id and not entry.title:  # nothing left to show: the entry goes, the day stays
                row.mealplan_entry = None
                self.session.flush()  # detach before deleting, or models.py would lock the day as manual
                if entry in self.session:
                    self.session.delete(entry)
            if note and locked is None:
                row.locked = True
        if locked is True:
            row.locked = True
        elif locked is False and row.locked:
            self._hand_back(row)
            replan = True
        self._commit()
        if replan:
            self.recalculate_quietly(batch_start, through)  # the day's batch and its leftovers follow the change
        return self.get(day, day)[0]

    # internals
    def _commit(self) -> None:
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def _own_entry(self, row: PlannerPlanDay) -> GroupMealPlan | None:
        """The day's Mealie entry if it still belongs to this household (its household follows its user).

        An entry created in this session has no household yet (its user isn't loaded); it is ours.
        """
        entry = row.mealplan_entry
        if entry is None:
            return None
        return entry if entry in self.session.new or entry.household_id == self.prepos.household_id else None

    def _hand_back(self, row: PlannerPlanDay) -> None:
        """Unlocking gives the day back to the planner: its entry goes, and the next run plans it afresh."""
        entry = self._own_entry(row)
        row.mealplan_entry, row.locked, row.source = None, False, "generated"
        if entry is not None:
            self.session.flush()  # detach before deleting, or models.py would lock the day again
            self.session.delete(entry)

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
        """Mirror edits made in Mealie's own planner: an edited or vanished entry locks its day as manual.

        Entries deleted through Mealie lock their day as they are deleted (see models.py); here only linked
        rows are compared. An entry now in another household is detached, never changed or deleted.
        """
        for row in rows:
            if is_orphan(row):
                row.locked = False
                continue
            if row.mealplan_entry_id is None:
                continue
            entry = self._own_entry(row)
            if entry is None or entry.date != row.date:  # gone, moved to another day or another household
                row.locked, row.source, row.mealplan_entry = True, "manual", None
                continue
            if row.locked:
                continue
            expected_recipe = row.recipe_id if row.kind == "cook" else None
            if entry.recipe_id is not None and entry.recipe_id != expected_recipe:
                row.kind, row.recipe_id, row.cooked_on = "cook", entry.recipe_id, None
                row.recipe_scale, row.convenience_item_id, row.convenience_units = entry.recipe_scale, None, 0
                row.locked, row.source = True, "manual"
            elif entry.recipe_id != expected_recipe or not (
                _is_planner_title(row, entry.title, items) or (entry.recipe_id is None and entry.title == entry.text)
            ):  # a note-only entry shows its note as the title (see patch_day)
                row.locked, row.source = True, "manual"

    def _run(self, segments: list[tuple[date, date, int]], filters: PlannerFilters | None) -> None:
        """Plans each (start, end, seed) segment; all of them in one transaction."""
        try:
            items = {c.id: c.name for c in self.prepos.convenience.get_all()}
            for start, end, seed in segments:
                self._plan_segment(start, end, filters, seed, items)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def _plan_segment(
        self, start: date, end: date, filters: PlannerFilters | None, seed: int, items: dict[UUID, str]
    ) -> None:
        rows = plan_rows(self.prepos, start, end)
        self._sync_drift(rows, items)
        self.session.flush()

        carry = self._carry(rows, start)
        inp = replace(
            load_input(self.prepos, self.repos, start, end, filters, seed),
            carry={day: plan_day for day, (plan_day, _) in carry.items()},
        )
        days = run_engine(inp)
        labels = self._labels(inp)

        stored = {row.date: row for row in rows}
        kept = {d.date for d in days if d.locked}  # the engine re-plans locked days it can't honour
        for row in rows:
            if row.date not in kept:
                entry = self._own_entry(row)
                row.mealplan_entry = None  # detach first: see models.py
                if entry is not None:
                    self.session.delete(entry)
                self.session.delete(row)
        self.session.flush()  # free the (household, date) keys and entry positions before inserting

        names = {r.id: r.name for r in inp.recipes}
        for d in days:
            if d.locked:
                stored[d.date].seed = seed  # a range keeps the seed of the run that last planned it
                self._refresh_locked(stored[d.date], d)
            else:
                # carried leftovers keep their batch's seed, so a later recalculation re-plans the batch as one
                day_seed = carry[d.date][1] if d.kind == "leftovers" and d.date in carry else seed
                self._add_day(d, day_seed, names, items, labels)
        self.session.flush()  # the next segment's history reads these rows

    def _carry(self, rows: list[PlannerPlanDay], start: date) -> dict[date, tuple[PlanDay, int]]:
        """Unlocked leftovers in the range of a batch cooked before `start`, with their seed.

        That cooking is not re-planned here, so its leftovers stay leftovers instead of becoming a new cook day.
        """
        early = [
            r
            for r in rows
            if r.kind == "leftovers" and not r.locked and r.recipe_id and r.cooked_on and r.cooked_on < start
        ]
        if not early:
            return {}
        first = min(r.cooked_on for r in early if r.cooked_on)
        cooks = {(r.date, r.recipe_id) for r in plan_rows(self.prepos, first, start) if r.kind == "cook"}
        return {
            r.date: (PlanDay(r.date, "leftovers", r.portions, r.recipe_id, cooked_on=r.cooked_on), r.seed)
            for r in early
            if (r.cooked_on, r.recipe_id) in cooks
        }

    def _refresh_locked(self, row: PlannerPlanDay, d: PlanDay) -> None:
        """A locked cook day keeps its recipe, but portions and scale follow the new coverage."""
        if row.kind != "cook":
            return
        row.portions, row.recipe_scale, row.flags = d.portions, d.recipe_scale, sorted(d.flags)
        if (entry := self._own_entry(row)) is not None and d.recipe_scale:
            entry.recipe_scale = d.recipe_scale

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
                    self.t, d.kind, names.get(d.recipe_id, "") if d.recipe_id else "", item, labels.get(d.date, "")
                )
            row.mealplan_entry = entry
        self.session.add(row)
