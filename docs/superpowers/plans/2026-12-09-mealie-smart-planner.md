# Mealie Smart Planner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Smart Planner to a Mealie fork that generates attendance-, rule- and leftover-aware dinner plans per household, and ship it as one Docker image for Unraid.

**Architecture:** A pure plan engine (`mealie/planner/engine/`, no database or network) decides every day of the plan. A service layer loads inputs from new `planner_*` tables and Mealie's recipes, runs the engine, and writes plan days plus native Mealie meal plan entries in a single commit. A Nuxt section under Household › Smart Planner talks to new `/api/households/smart-planner/*` and `/api/groups/smart-planner/*` routes.

**Tech Stack:** Python 3.14, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, `python-dateutil` (rrule), pytest; Nuxt 4, Vue 3, Vuetify 4, TypeScript, Vitest; `uv` and `mise` task runner; GitHub Actions, GHCR.

**Spec:** `docs/superpowers/specs/2026-12-09-mealie-smart-planner-design.md`

## Global Constraints

- Fork base: `mealie-recipes/mealie` tag `v3.32.0`; all work on branch `planner`.
- New tables are prefixed `planner_`; no existing Mealie table or column changes.
- Existing Mealie files may only receive these registrations: `mealie/routes/__init__.py`, `mealie/db/models/_all_models.py`, `mealie/app.py`, `frontend/app/lib/api/client-user.ts`, `frontend/app/components/Layout/DefaultLayout.vue`, `frontend/app/lang/locales/en-US.ts`, `frontend/app/lang/locales/de-DE.ts`, `.github/workflows/*`.
- Never hand-edit `frontend/app/lib/api/types/`; run `mise run dev:generate` after schema changes.
- Follow Mealie's conventions from its `AGENTS.md`: controller/service/repository layering, schema suffixes (`XCreate`, `XUpdate`, `XSave`, `XOut`), `MealieModel` for requests and `MealieOutModel` for responses, `uv run` for Python, type hints that pass mypy.
- Defaults (exact): `keeps_days` 3, `batch_friendly` true, `portion_factor` 1.0, `default_horizon_weeks` 4, `variety_window_days` 14, `max_batch_days` 3, effort thresholds `< 1800 s` fast, `1800–3600 s` normal, `> 3600 s` elaborate, no time → normal, `effort_by_weekday` Mon–Fri `{fast, normal}` and Sat–Sun `{fast, normal, elaborate}`, `ai_mood_enabled` false.
- Scoring (exact): favorite +3; rating +0.5 × rating; per home member love +2, like +1, dislike −2 per matching tag; mood tag match +3; recency `+min(days_since_last_made / 30, 1)` with never-made = +1; AI ranking replaces mood points with `3 × (1 − rank / len(ranking))`.
- Selection: top 5 by score, weighted pick with weights `score − min(top5) + 1`, `random.Random(seed)` consumed in date order.
- Scale: `round(total_portions / servings / 0.25) × 0.25`, minimum 0.25; servings 0 → scale 1.0 with flag `missing_servings`.
- AI: at most 100 candidates, 15-second timeout.
- Plan range: `to >= from`, at most 366 days.
- Permissions: household settings, members and preferences require `Perm.HOUSEHOLD_MANAGE`; tag dimensions and recipe profiles require `Perm.GROUP_ORGANIZE`; everything else is any household member.
- UI strings: English and German only, in `frontend/app/lang/messages/smart-planner/en-US.json` and `de-DE.json`.
- Commit messages: Conventional Commits, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Local date vs UTC.** Shortly after midnight local time, "today" must be the local date (container `TZ`). Services call one helper `planner_today()`; Task 7 tests it with a patched clock.
2. **Recipe deleted in Mealie while planned.** Plan days that reference it must not break the plan page. The foreign key uses `ondelete="SET NULL"`; the next recalculation treats such days as unlocked. Task 7 tests it.
3. **Member removed mid-plan.** Their preferences, weekly pattern and exceptions disappear with them, and the plan recalculates. Task 6 tests the cascade.
4. **Household with no planner members.** Generating must return a clear 422 ("add household members first") instead of a plan full of "nobody home". Task 7 tests it.
5. **Overlapping attendance exceptions.** The most recently created one wins. Task 2 tests it.

---

## File Structure

```
mealie/planner/
  __init__.py
  engine/
    __init__.py          re-exports generate, PlanInput, PlanDay and types
    types.py             frozen dataclasses and literals (Task 2)
    classify.py          attendance, rule dates, day classification (Task 2)
    recipes.py           effort, filters, eligibility, scoring, pick (Task 3)
    generate.py          the day walk, coverage, convenience, scale (Task 4)
  models.py              SQLAlchemy models for all planner_ tables (Task 5)
  schemas.py             Pydantic schemas (Task 5)
  repos.py               PlannerRepos factory of scoped repositories (Task 5)
  services/
    today.py             planner_today() (Task 7)
    loader.py            DB rows -> PlanInput (Task 7)
    plan_service.py      generate, shuffle, recalculate, patch, suggestions, search (Task 7)
    ai_mood.py           AI ranking (Task 8)
    daily.py             daily convenience job (Task 9)
  prompts/mood-ranking.txt (Task 8)
  routes/
    __init__.py          household_router, group_router (Task 6)
    controller_config.py settings, members, attendance, rules, overrides, moods, convenience (Task 6)
    controller_group.py  tag dimensions, recipe profiles (Task 6)
    controller_plan.py   plan endpoints (Task 7)
mealie/alembic/versions/<generated>_add_smart_planner_tables.py (Task 5)
tests/unit_tests/planner/ (Tasks 2–4, 8, 9)
tests/integration_tests/planner/ (Tasks 5–7, 9)
frontend/app/lib/api/user/smart-planner.ts (Task 10)
frontend/app/composables/use-smart-planner-filters.ts (+ .test.ts) (Task 11)
frontend/app/components/Domain/SmartPlanner/*.vue (Tasks 10–12)
frontend/app/pages/household/smart-planner/{index,find,attendance,rules,convenience,settings}.vue (Tasks 10–12)
frontend/app/lang/messages/smart-planner/{en-US,de-DE}.json (Tasks 10–12)
.github/workflows/planner-image.yml (Task 13)
docs/docs/documentation/smart-planner.md (Task 13)
```

---

### Task 1: Fork and branch setup

**Files:**
- Modify: `.github/workflows/` (disable upstream-only workflows)
- Create: `docs/superpowers/specs/2026-12-09-mealie-smart-planner-design.md`, `docs/superpowers/plans/2026-12-09-mealie-smart-planner.md` (copied in)

**Interfaces:**
- Produces: a fork with branch `planner` at `v3.32.0`, a working dev environment, and a green baseline test run.

- [ ] **Step 1: Fork and clone** (the user confirms the GitHub account first)

Run: `gh repo fork mealie-recipes/mealie --clone=false` then clone the fork into the chosen local folder, `git fetch upstream --tags`, `git switch -c planner v3.32.0`.

- [ ] **Step 2: Disable upstream-only workflows**

Delete `auto-merge-dependencies.yml`, `auto-merge-l10n.yml`, `locale-sync.yml`, `release-drafter.yml`, `release.yml`, `publish.yml`, `nightly.yml`, `docs.yml`, `stale.yml`. Keep `test-backend.yml`, `test-frontend.yml`, `pull-requests.yml`, `codeql.yml`, `partial-trivy-container-scanning.yml`, `build-package.yml`. Delete `renovate.json`.

- [ ] **Step 3: Install and run the baseline**

Run: `mise install && mise run setup && mise run py:test && mise run ui:test`
Expected: all pass. Record the counts in the commit body.

- [ ] **Step 4: Commit**

```bash
git add -A && git commit -m "chore: set up smart planner fork"
```

---

### Task 2: Engine types and day classification

**Files:**
- Create: `mealie/planner/__init__.py`, `mealie/planner/engine/__init__.py`, `mealie/planner/engine/types.py`, `mealie/planner/engine/classify.py`
- Test: `tests/unit_tests/planner/__init__.py`, `tests/unit_tests/planner/conftest.py`, `tests/unit_tests/planner/test_classify.py`

**Interfaces:**
- Produces, in `types.py`:
  - `DayKind = Literal["cook","leftovers","convenience","eat_out","takeout","nobody_home","no_match"]`
  - `DayClass = Literal["nobody_home","eat_out","takeout","lazy","cook","normal"]`
  - `Effort = Literal["fast","normal","elaborate"]`, `PrefLevel = Literal["love","like","dislike","never"]`, `Dimension = Literal["cuisine","mood","flavor"]`
  - `Member(id: UUID, portion_factor: float, user_id: UUID | None)`
  - `AttendanceException(member_id: UUID, date_from: date, date_to: date, home: bool)`; list order = creation order
  - `EatOutRule(kind: Literal["eat_out","takeout"], rrule: str, start_date: date, end_date: date | None, label: str)`
  - `MoodPeriod(date_from: date, date_to: date, mood_tag_ids: frozenset[UUID], ai_ranking: tuple[UUID, ...] | None)`
  - `RecipeCandidate(id: UUID, name: str, tag_ids: frozenset[UUID], total_time_seconds: int | None, prep_time_seconds: int | None, servings: float, rating: float | None, favorited_by: frozenset[UUID], last_made: date | None, keeps_days: int = 3, batch_friendly: bool = True, effort_override: Effort | None = None)`
  - `ConvenienceItem(id: UUID, name: str, feeds: float, stock: int)`
  - `Filters(tags: dict[Dimension, frozenset[UUID]] = {}, efforts: frozenset[Effort] = frozenset(), favorites_of: frozenset[UUID] = frozenset())`
  - `EngineSettings(variety_window_days: int = 14, max_batch_days: int = 3, effort_by_weekday: dict[int, frozenset[Effort]] = <spec default>)`
  - `PlanDay(date: date, kind: DayKind, portions: float, recipe_id: UUID | None = None, cooked_on: date | None = None, recipe_scale: float | None = None, convenience_item_id: UUID | None = None, convenience_units: int = 0, locked: bool = False, flags: frozenset[str] = frozenset())` (mutable dataclass, all others frozen)
  - `PlanInput(start: date, end: date, members: tuple[Member, ...], pattern: dict[tuple[UUID, int], bool], exceptions: tuple[AttendanceException, ...], rules: tuple[EatOutRule, ...], overrides: dict[date, Literal["lazy","eat_out","takeout","cook"]], moods: tuple[MoodPeriod, ...], recipes: tuple[RecipeCandidate, ...], preferences: dict[UUID, dict[UUID, PrefLevel]], convenience: tuple[ConvenienceItem, ...], settings: EngineSettings, locked: dict[date, PlanDay], history: dict[UUID, tuple[date, ...]], filters: Filters | None, seed: int)`
- Produces, in `classify.py`:
  - `members_home(day: date, inp: PlanInput) -> tuple[Member, ...]`
  - `portions_on(day: date, inp: PlanInput) -> float`
  - `rule_dates(rule: EatOutRule, start: date, end: date) -> set[date]` (uses `dateutil.rrule.rrulestr` with `dtstart=rule.start_date`, clipped to `end_date`)
  - `classify_day(day: date, inp: PlanInput, rule_hits: dict[date, Literal["eat_out","takeout"]]) -> DayClass`

`conftest.py` provides builders used by Tasks 2–4: `member(factor=1.0, user_id=None)`, `recipe(**kw)` with defaults servings 4 and total time 1200 s, `plan_input(start, end, **overrides)` with everyone home and all spec defaults.

Reference dates: 2026-12-07 is a Monday; December 2026 has five Wednesdays (last 2026-12-30); November 2026 has four (last 2026-11-25).

- [ ] **Step 1: Write the failing tests**

```python
def test_last_wednesday_rule_handles_four_and_five_wednesday_months():
    rule = EatOutRule("eat_out", "FREQ=MONTHLY;BYDAY=-1WE", date(2026, 11, 1), None, "")
    assert rule_dates(rule, date(2026, 11, 1), date(2026, 12, 31)) == {date(2026, 11, 25), date(2026, 12, 30)}


def test_every_friday_rule_respects_end_date():
    rule = EatOutRule("takeout", "FREQ=WEEKLY;BYDAY=FR", date(2026, 12, 1), date(2026, 12, 20), "")
    assert rule_dates(rule, date(2026, 12, 1), date(2026, 12, 31)) == {
        date(2026, 12, 4),
        date(2026, 12, 11),
        date(2026, 12, 18),
    }


def test_portions_sum_factors_of_members_home():
    a, b = member(1.0), member(0.5)
    inp = plan_input(date(2026, 12, 7), date(2026, 12, 8), members=(a, b), pattern={(b.id, 1): False})
    assert portions_on(date(2026, 12, 7), inp) == 1.5
    assert portions_on(date(2026, 12, 8), inp) == 1.0


def test_most_recent_exception_wins_on_overlap():
    a = member()
    inp = plan_input(
        ...,
        members=(a,),
        exceptions=(
            AttendanceException(a.id, date(2026, 12, 1), date(2026, 12, 31), home=False),
            AttendanceException(a.id, date(2026, 12, 10), date(2026, 12, 10), home=True),
        ),
    )
    assert portions_on(date(2026, 12, 10), inp) == 1.0
    assert portions_on(date(2026, 12, 11), inp) == 0.0


def test_classification_precedence():
    # nobody home beats an override; override beats a rule; rule beats normal
    ...
    assert classify_day(away_day_with_lazy_override, inp, hits) == "nobody_home"
    assert classify_day(friday_with_cook_override, inp, {friday: "takeout"}) == "cook"
    assert classify_day(friday, inp, {friday: "takeout"}) == "takeout"
    assert classify_day(monday, inp, {}) == "normal"
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/unit_tests/planner/test_classify.py -v`
Expected: FAIL with `ModuleNotFoundError: mealie.planner`

- [ ] **Step 3: Implement `types.py` and `classify.py`** with the interfaces above. Weekday index follows `date.weekday()` (0 = Monday); a missing pattern entry means home.

- [ ] **Step 4: Run and verify pass**

Run: `uv run pytest tests/unit_tests/planner/test_classify.py -v && uv run mypy mealie/planner`
Expected: PASS, no mypy errors

- [ ] **Step 5: Commit**

```bash
git add mealie/planner tests/unit_tests/planner
git commit -m "feat(planner): add engine types and day classification"
```

---

### Task 3: Recipe effort, filters, eligibility and scoring

**Files:**
- Create: `mealie/planner/engine/recipes.py`
- Test: `tests/unit_tests/planner/test_recipes.py`

**Interfaces:**
- Consumes: Task 2 types.
- Produces:
  - `effort_of(r: RecipeCandidate) -> Effort`
  - `matches_filters(r: RecipeCandidate, f: Filters | None, tag_dimension: dict[UUID, Dimension]) -> bool`: OR within a dimension, AND across dimensions and efforts; `favorites_of` non-empty → `r.favorited_by & f.favorites_of` must be non-empty
  - `eligible(r: RecipeCandidate, cook_day: date, span: list[date], people: frozenset[UUID], inp: PlanInput, history: dict[UUID, list[date]], tag_dimension: dict[UUID, Dimension]) -> bool`: applies the spec's hard filters. Span length in calendar days is `(span[-1] - cook_day).days + 1`; a span of more than one day needs `batch_friendly` and `keeps_days > (span[-1] - cook_day).days`. Variety: excluded if any history date `d` has `abs((cook_day - d).days) < variety_window_days`.
  - `score(r: RecipeCandidate, day: date, people: frozenset[UUID], inp: PlanInput) -> float`
  - `pick(scored: list[tuple[float, RecipeCandidate]], rng: random.Random) -> RecipeCandidate`

`PlanInput` gains `tag_dimension: dict[UUID, Dimension]` (add it in this task; the Task 2 builder sets it to `{}` by default).

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize(
    "total,expected", [(1799, "fast"), (1800, "normal"), (3600, "normal"), (3601, "elaborate"), (None, "normal")]
)
def test_effort_thresholds(total, expected):
    assert effort_of(recipe(total_time_seconds=total, prep_time_seconds=None)) == expected


def test_effort_override_wins():
    assert effort_of(recipe(total_time_seconds=7200, effort_override="fast")) == "fast"


def test_filters_or_within_dimension_and_across():
    # cuisine {korean, japanese} AND flavor {spicy}
    assert matches_filters(korean_spicy, f, dims)
    assert not matches_filters(korean_mild, f, dims)
    assert not matches_filters(german_spicy, f, dims)


def test_never_tag_excludes_only_when_member_home():
    # member b marks spicy as never
    assert not eligible(spicy, day, [day], frozenset({a.id, b.id}), inp, {}, dims)
    assert eligible(spicy, day, [day], frozenset({a.id}), inp, {}, dims)


def test_variety_window_uses_history_both_directions():
    assert not eligible(
        r, date(2026, 12, 20), [date(2026, 12, 20)], people, inp, {r.id: [date(2026, 12, 7)]}, dims
    )  # 13 days
    assert eligible(
        r, date(2026, 12, 21), [date(2026, 12, 21)], people, inp, {r.id: [date(2026, 12, 7)]}, dims
    )  # 14 days


def test_keeps_days_and_batch_friendly_limit_span():
    span3 = [date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)]
    assert not eligible(recipe(keeps_days=2), span3[0], span3, people, inp, {}, dims)
    assert not eligible(recipe(batch_friendly=False), span3[0], span3, people, inp, {}, dims)
    assert eligible(recipe(keeps_days=3), span3[0], span3, people, inp, {}, dims)


def test_effort_by_weekday():
    slow = recipe(total_time_seconds=5400)
    assert not eligible(slow, date(2026, 12, 7), [date(2026, 12, 7)], people, inp, {}, dims)  # Monday
    assert eligible(slow, date(2026, 12, 12), [date(2026, 12, 12)], people, inp, {}, dims)  # Saturday


def test_score_adds_spec_points():
    # favorited by a home member's user, rating 4, home member loves one of its tags, never made
    assert score(r, day, frozenset({a.id}), inp) == 3 + 2.0 + 2 + 1


def test_ai_ranking_replaces_mood_points():
    # mood period tags match r1; ai_ranking == (r2.id, r1.id)
    assert score(r2, day, people, inp) > score(r1, day, people, inp)


def test_pick_is_deterministic_for_a_seed():
    assert pick(scored, random.Random(7)).id == pick(scored, random.Random(7)).id
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/unit_tests/planner/test_recipes.py -v`
Expected: FAIL with `ImportError` for `mealie.planner.engine.recipes`

- [ ] **Step 3: Implement `recipes.py`.** Effort falls back from `total_time_seconds` to `prep_time_seconds`. Mood points use the first mood period containing `day`. Ties in `pick` sort by recipe name, so order never depends on input order.

- [ ] **Step 4: Run and verify pass**

Run: `uv run pytest tests/unit_tests/planner -v && uv run mypy mealie/planner`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add mealie/planner/engine tests/unit_tests/planner
git commit -m "feat(planner): add recipe eligibility and scoring"
```

---

### Task 4: Plan generation walk

**Files:**
- Create: `mealie/planner/engine/generate.py`
- Modify: `mealie/planner/engine/__init__.py` (export `generate`)
- Test: `tests/unit_tests/planner/test_generate.py`

**Interfaces:**
- Consumes: Tasks 2–3.
- Produces: `generate(inp: PlanInput) -> list[PlanDay]`, one `PlanDay` per date from `inp.start` to `inp.end` inclusive, in date order.

Algorithm (what the signature doesn't decide):

```
rng = Random(inp.seed); history = copy of inp.history plus locked cook days
rule_hits = union of rule_dates over active rules (later rule in list wins on clash)
reserved = {item_id: units} from locked convenience days
covered: dict[date, PlanDay]                      # leftovers assigned by an earlier cook
for day in range:
    if day in inp.locked and inp.locked[day].kind != "cook": emit copy of locked day; continue
    cls = classify_day(day, inp, rule_hits)
    if day not in inp.locked:
        if cls in (nobody_home, eat_out, takeout): emit that kind; continue
        if day in covered and cls != "cook": emit covered[day]; continue
        if cls == "lazy": emit convenience_day(day); continue
    # normal day, forced cook, or locked cook
    span = [day] + following days d (in order) that are normal or lazy, not locked, not forced cook,
           skipping nobody_home/eat_out/takeout days, until len(span) == max_batch_days or plan end
    if locked cook (recipe r fixed):
        shrink span from the end until (span[-1] - day).days < r.keeps_days and (len(span) == 1 or r.batch_friendly)
    else:
        while span:
            people = union of member ids from members_home over span
            cands = [r for r in recipes if matches_filters(r, inp.filters, ...) and eligible(r, day, span, people, ...)]
            if cands: break
            span = span[:-1]
        if not span: emit no_match(day); continue
        r = pick(top 5 of cands by score(r, day, people, inp), rng)
    emit cook(day, r, scale over span, locked=day in inp.locked)
    for d in span[1:]: covered[d] = leftovers(d, cooked_on=day, recipe_id=r.id)
    history[r.id].append(day)
```

`convenience_day`: units = `ceil(portions / feeds)`; choose the item with the largest `stock − reserved ≥ units` (ties by name), add to `reserved`; otherwise `convenience` with no item.

- [ ] **Step 1: Write the failing tests**

```python
def test_friday_takeout_is_skipped_by_leftovers():
    # Mon 2026-12-07 .. Sun 12-13, every Friday takeout, many recipes keeping 3 days
    kinds = [d.kind for d in generate(inp)]
    assert kinds == ["cook", "leftovers", "leftovers", "cook", "takeout", "leftovers", "cook"]


def test_shelf_life_counts_calendar_days_across_takeout():
    # recipes keep 2 days: Thu cook, Fri takeout, Sat is 2 days later -> new cook
    assert by_date[date(2026, 12, 12)].kind == "cook"


def test_nobody_home_week_stops_batching():
    # everyone away 12-14..12-20; plan 12-10..12-20
    assert by_date[date(2026, 12, 13)].kind == "cook"
    assert by_date[date(2026, 12, 13)].recipe_scale == scale_for_one_day
    assert all(by_date[d].kind == "nobody_home" for d in dates(12, 14, 12, 20))


def test_partial_attendance_scales_portions():
    # a=1.0, b=0.5 away Tuesday, max_batch_days=1, servings 2
    assert (days[0].portions, days[0].recipe_scale) == (1.5, 0.75)
    assert (days[1].portions, days[1].recipe_scale) == (1.0, 0.5)


def test_lazy_day_prefers_leftovers_then_stock_then_buy():
    assert after_cook_lazy.kind == "leftovers"
    assert first_day_lazy_with_stock.kind == "convenience" and first_day_lazy_with_stock.convenience_units == 1
    assert (
        first_day_lazy_without_stock.kind == "convenience" and first_day_lazy_without_stock.convenience_item_id is None
    )


def test_convenience_units_round_up():
    # portions 3, feeds 2 -> 2 units
    assert day.convenience_units == 2


def test_forced_cook_interrupts_leftovers():
    assert by_date[date(2026, 12, 8)].kind == "cook"


def test_span_shrinks_before_no_match():
    # one recipe keeping 2 days, max_batch_days 3, three normal days, variety window 14
    assert kinds == ["cook", "leftovers", "no_match"]


def test_no_candidate_gives_no_match_and_continues():
    assert kinds == ["no_match", "cook", ...]


def test_locked_days_survive_and_locked_cook_rescales():
    assert by_date[locked_eat_out_day] == inp.locked[locked_eat_out_day]
    assert by_date[locked_cook_day].recipe_id == locked_recipe.id
    assert by_date[locked_cook_day].recipe_scale == expected_new_scale


def test_missing_servings_flags_and_scale_one():
    assert day.recipe_scale == 1.0 and "missing_servings" in day.flags


def test_variety_applies_within_one_run():
    # two recipes, max_batch_days 1, four normal days
    assert [d.kind for d in days] == ["cook", "cook", "no_match", "no_match"]


def test_same_seed_same_plan_new_seed_differs():
    assert generate(inp) == generate(inp)
    assert [d.recipe_id for d in generate(inp)] != [d.recipe_id for d in generate(replace(inp, seed=SEED_B))]
```

Pick `SEED_B` while implementing so the last assertion holds; the test stays deterministic.

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/unit_tests/planner/test_generate.py -v`
Expected: FAIL with `ImportError: cannot import name 'generate'`

- [ ] **Step 3: Implement `generate(inp)`** following the algorithm above.

- [ ] **Step 4: Run and verify pass**

Run: `uv run pytest tests/unit_tests/planner -v && uv run mypy mealie/planner`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add mealie/planner/engine tests/unit_tests/planner
git commit -m "feat(planner): generate plans with leftovers and convenience food"
```

---

### Task 5: Database models, migration, schemas, repositories

**Files:**
- Create: `mealie/planner/models.py`, `mealie/planner/schemas.py`, `mealie/planner/repos.py`, `mealie/alembic/versions/<generated>_add_smart_planner_tables.py`
- Modify: `mealie/db/models/_all_models.py` (add `from mealie.planner.models import *`)
- Test: `tests/integration_tests/planner/__init__.py`, `tests/integration_tests/planner/test_planner_repos.py`

**Interfaces:**
- Produces models (one per spec §4 table) using `SqlAlchemyBase, BaseMixins`, `GUID` ids, `auto_init()`: `PlannerTagDimension`, `PlannerRecipeProfile`, `PlannerMember`, `PlannerMemberPreference`, `PlannerAttendancePattern`, `PlannerAttendanceException`, `PlannerEatOutRule`, `PlannerDayOverride`, `PlannerMoodPeriod`, `PlannerConvenienceItem`, `PlannerPlanDay`, `PlannerHouseholdSettings`.
  - Member children (`preference`, `attendance_pattern`, `attendance_exception`) use `ForeignKey(..., ondelete="CASCADE")` and `cascade="all, delete-orphan"`.
  - `PlannerPlanDay.recipe_id` and `PlannerRecipeProfile.recipe_id` reference `recipes.id`; the plan day uses `ondelete="SET NULL"`, the profile uses `ondelete="CASCADE"`. `mealplan_entry_id` references `group_meal_plans.id` with `ondelete="SET NULL"`.
  - Every household-scoped table has `group_id` and `household_id`, indexed.
- Produces schemas `XCreate` / `XSave` / `XOut` for each table, plus `PlanDayOut` (adds `recipe: RecipeSummary | None` and `flags: list[str]`) and `PlannerFilters` (`cuisine: list[UUID4]`, `mood: list[UUID4]`, `flavor: list[UUID4]`, `efforts: list[Effort]`, `favorites_only: bool`).
- Produces `PlannerRepos(session, group_id, household_id)` with `HouseholdRepositoryGeneric` / `GroupRepositoryGeneric` properties named `settings`, `members`, `preferences`, `pattern`, `exceptions`, `rules`, `overrides`, `moods`, `convenience`, `plan_days`, `tag_dimensions`, `recipe_profiles`.

- [ ] **Step 1: Write the failing tests**

```python
def test_household_repos_are_scoped(unique_user, h2_user):
    PlannerRepos(session, unique_user.group_id, unique_user.household_id).members.create(member_save("A"))
    assert PlannerRepos(session, h2_user.group_id, h2_user.household_id).members.get_all() == []


def test_member_delete_cascades(unique_user):
    # create member with a preference, a pattern row and an exception, then delete the member
    assert repos.preferences.get_all() == [] and repos.pattern.get_all() == [] and repos.exceptions.get_all() == []


def test_deleting_recipe_nulls_plan_day_recipe(unique_user):
    assert repos.plan_days.get_one(day_id).recipe_id is None
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/integration_tests/planner/test_planner_repos.py -v`
Expected: FAIL with `ModuleNotFoundError: mealie.planner.models`

- [ ] **Step 3: Implement models, schemas and repos; generate the migration**

Run: `mise run py:migrate -- "add smart planner tables"` and check that the generated file only creates `planner_*` tables.

- [ ] **Step 4: Run and verify pass**

Run: `uv run pytest tests/integration_tests/planner tests/unit_tests -v` (the unit suite includes Mealie's migration checks)
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add mealie/planner mealie/db/models/_all_models.py mealie/alembic/versions tests/integration_tests/planner
git commit -m "feat(planner): add planner tables and repositories"
```

---

### Task 6: Configuration API

**Files:**
- Create: `mealie/planner/routes/__init__.py`, `mealie/planner/routes/controller_config.py`, `mealie/planner/routes/controller_group.py`
- Modify: `mealie/routes/__init__.py` (import `mealie.planner.routes` and include `household_router` and `group_router`)
- Test: `tests/integration_tests/planner/test_planner_config_api.py`

**Interfaces:**
- Consumes: Task 5 repos and schemas; Task 2 `rule_dates`.
- Produces routes (prefix `/api/households/smart-planner`, controllers inherit `BaseUserController` with `@controller(router)`):
  - `GET/PUT /settings` (PUT: `HOUSEHOLD_MANAGE`)
  - `GET/POST /members`, `PUT/DELETE /members/{id}`, `PUT /members/{id}/preferences` (writes: `HOUSEHOLD_MANAGE`)
  - `GET/PUT /attendance/pattern`, `GET/POST /attendance/exceptions`, `PUT/DELETE /attendance/exceptions/{id}`
  - `GET/POST /rules`, `PUT/DELETE /rules/{id}`, `GET /rules/{id}/preview?count=5` → `list[date]`
  - `GET/POST /overrides`, `DELETE /overrides/{date}`
  - `GET/POST /moods`, `PUT/DELETE /moods/{id}`
  - `GET/POST /convenience`, `PUT/DELETE /convenience/{id}`, `POST /convenience/{id}/adjust` (body `{"delta": int}`)
- Group routes (prefix `/api/groups/smart-planner`, writes need `GROUP_ORGANIZE`): `GET/PUT /tag-dimensions`, `GET/PUT /recipe-profiles` (PUT takes a list, upserts by `recipe_id`).
- Every mutating config route calls `PlanService.recalculate_from(day)` once Task 7 exists. In this task, call a no-op hook `on_config_changed(from_day: date)` in `controller_config.py` that Task 7 replaces.

- [ ] **Step 1: Write the failing tests**

```python
def test_crud_member_and_preferences(api_client, unique_user): ...  # 201, then GET lists it with preferences
def test_settings_write_requires_household_manage(api_client, unique_user_without_manage): assert resp.status_code == 403
def test_tag_dimensions_write_requires_organize(api_client, user_without_organize): assert resp.status_code == 403
def test_invalid_rrule_rejected(api_client, unique_user):
    assert api_client.post(rules_url, json={..., "rrule": "FREQ=SOMETIMES"}, headers=...).status_code == 422
def test_rule_preview_returns_next_five(api_client, unique_user):
    # FREQ=WEEKLY;BYDAY=FR starting 2026-12-01
    assert resp.json() == ["2026-12-04", "2026-12-11", "2026-12-18", "2026-12-25", "2027-01-01"]
def test_other_household_gets_404(api_client, unique_user, h2_user):
    assert api_client.get(f"{members_url}/{member_id}", headers=h2_user.token).status_code == 404
def test_convenience_adjust_never_below_zero(api_client, unique_user):
    assert resp.json()["stock"] == 0
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/integration_tests/planner/test_planner_config_api.py -v`
Expected: FAIL with 404 on every route

- [ ] **Step 3: Implement the controllers.** Validate `rrule` by parsing it with `rrulestr` in a Pydantic validator on `EatOutRuleCreate`. Rule preview counts from `max(today, start_date)`.

- [ ] **Step 4: Run and verify pass**

Run: `mise run dev:generate && uv run pytest tests/integration_tests/planner -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add mealie/planner mealie/routes/__init__.py tests frontend/app/lib/api/types
git commit -m "feat(planner): add configuration API"
```

---

### Task 7: Plan service and plan API

**Files:**
- Create: `mealie/planner/services/__init__.py`, `today.py`, `loader.py`, `plan_service.py`, `mealie/planner/routes/controller_plan.py`
- Modify: `mealie/planner/routes/__init__.py`, `mealie/planner/routes/controller_config.py` (replace the no-op hook)
- Test: `tests/integration_tests/planner/test_planner_plan_api.py`, `tests/unit_tests/planner/test_today.py`

**Interfaces:**
- Consumes: Task 4 `generate`; Task 5 repos; Mealie `AllRepositories` (`recipes`, `meals`), `GroupMealPlan`, `PlanEntryType.dinner`, `RepositoryMeals._insert_position`.
- Produces:
  - `planner_today() -> date`: the local date from `datetime.now().astimezone()`
  - `load_input(prepos: PlannerRepos, repos: AllRepositories, start: date, end: date, filters: PlannerFilters | None, seed: int) -> PlanInput`
  - `class PlanService(prepos, repos, user)`:
    - `generate(start: date, end: date, filters: PlannerFilters | None, seed: int | None) -> list[PlanDayOut]`
    - `shuffle(start: date, end: date) -> list[PlanDayOut]` (new random seed)
    - `recalculate_from(day: date) -> None` (from `max(day, planner_today())` to the last stored plan day; no-op without a plan)
    - `patch_day(day: date, recipe_id: UUID | None, locked: bool | None, note: str | None) -> PlanDayOut`
    - `suggestions(day: date, filters: PlannerFilters | None, limit: int = 20) -> list[RecipeSummary]`
    - `search(filters: PlannerFilters) -> list[RecipeSummary]`
  - Routes under `/api/households/smart-planner/plan`: `GET ?from=&to=`, `POST /generate`, `POST /shuffle`, `PATCH /{date}`, `GET /{date}/suggestions`, and `GET /api/households/smart-planner/recipes/search`.
- Writing rules:
  - Before generating, sync drift: for each stored unlocked day with `mealplan_entry_id`, load the entry. Changed recipe → `kind="cook"`, recipe from the entry, `locked=True`, `source="manual"`. Changed title → `locked=True`, `source="manual"`. Missing entry → `locked=True`, `source="manual"`, `mealplan_entry_id=None`. Days whose `recipe_id` became null (recipe deleted) are treated as unlocked.
  - Delete the Mealie entries and plan rows of unlocked days in range, then add new `PlannerPlanDay` rows and `GroupMealPlan` rows (mapping table in spec §4) through `session.add`, and commit once. On any exception, `session.rollback()` and re-raise.
  - Validation: `to < from` or a range over 366 days → 422; no planner members → 422 with message key `smart-planner.no-members`.

- [ ] **Step 1: Write the failing tests**

```python
def test_generate_writes_plan_and_mealie_entries(api_client, unique_user):
    # 2 members, 6 recipes, every Friday takeout, plan 2026-12-07..2026-12-13
    days = resp.json()
    assert [d["kind"] for d in days] == ["cook", "leftovers", "leftovers", "cook", "takeout", "leftovers", "cook"]
    entries = meals_between(unique_user, "2026-12-07", "2026-12-13")
    assert {e["title"] for e in entries if e["recipeId"] is None} >= {"Takeout"}
    assert all(e["entryType"] == "dinner" for e in entries)
    assert next(e for e in entries if e["date"] == "2026-12-08")["recipeId"] is None   # leftovers: no recipe link

def test_nobody_home_writes_no_entry(api_client, unique_user): ...
def test_regenerate_keeps_locked_day(api_client, unique_user): ...
def test_edit_in_mealie_planner_locks_day(api_client, unique_user):
    # change the recipe of a planner entry via /api/households/mealplans/{id}, then regenerate
    assert day["locked"] is True and day["recipeId"] == new_recipe_id
def test_deleted_mealie_entry_is_not_recreated(api_client, unique_user): ...
def test_deleted_recipe_does_not_break_plan(api_client, unique_user):
    assert api_client.get(plan_url, headers=...).status_code == 200
def test_attendance_change_recalculates(api_client, unique_user):
    # mark everyone away on a planned cook day -> it becomes nobody_home
def test_range_validation(api_client, unique_user):
    assert post(generate, {"from": "2026-12-10", "to": "2026-12-01"}).status_code == 422
    assert post(generate, {"from": "2026-12-01", "to": "2027-12-31"}).status_code == 422
def test_generate_without_members_is_422(api_client, unique_user): ...
def test_failed_write_rolls_back(api_client, unique_user, monkeypatch):
    # make session.add raise on the 3rd GroupMealPlan; afterwards no new plan days or entries exist
def test_search_combines_filters(api_client, unique_user): ...
def test_plan_isolated_between_households(api_client, unique_user, h2_user): ...
```

```python
def test_planner_today_uses_local_date(monkeypatch):
    # freeze now() to 2026-12-09T23:30:00+00:00 with TZ=Europe/Berlin
    assert planner_today() == date(2026, 12, 10)
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/integration_tests/planner/test_planner_plan_api.py tests/unit_tests/planner/test_today.py -v`
Expected: FAIL (routes 404, `ImportError`)

- [ ] **Step 3: Implement** the loader, the service and the controller. The loader maps `PlannerFilters.favorites_only` to `Filters.favorites_of` = the user ids of the household's planner members that have an account. It reads `last_made` per household from `HouseholdToRecipe`, favorites from the recipe's `favorited_by`, and history from stored plan days in the variety window before `start`. Check that `RepositoryMeals._insert_position` does not commit before relying on it; if it does, compute the position with the same query inline.

- [ ] **Step 4: Run and verify pass**

Run: `mise run dev:generate && uv run pytest tests/integration_tests/planner tests/unit_tests/planner -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add mealie/planner tests frontend/app/lib/api/types
git commit -m "feat(planner): generate and store plans with Mealie entries"
```

---

### Task 8: AI mood ranking

**Files:**
- Create: `mealie/planner/services/ai_mood.py`, `mealie/planner/prompts/mood-ranking.txt`
- Modify: `mealie/planner/routes/controller_config.py` (mood create and update call the ranker when `ai_prompt` is set)
- Test: `tests/unit_tests/planner/test_ai_mood.py`

**Interfaces:**
- Consumes: Mealie `OpenAIService(repos).get_response(prompt, message, response_schema=...)`, `OpenAIBase`, `OpenAINotEnabledException`.
- Produces:
  - `class MoodRanking(OpenAIBase): recipe_ids: list[UUID4]`
  - `async rank_for_mood(service: OpenAIService, prompt_text: str, candidates: list[RecipeCandidate], tag_names: dict[UUID, str]) -> tuple[UUID, ...] | None`: sends at most 100 candidates as lines `id | name | tag1, tag2`; drops ids not among candidates; returns `None` on `OpenAINotEnabledException`, any exception, an empty result, or `asyncio.wait_for` timeout of 15 s.
  - A mood period with `ai_prompt` stores the result in `ai_ranking`. A `None` result stores null, and the API response includes `"aiFallback": true` so the UI can show the notice.

- [ ] **Step 1: Write the failing tests**

```python
async def test_ranking_keeps_only_known_ids(fake_service_returning([b.id, unknown, a.id])):
    assert await rank_for_mood(svc, "cozy", [a, b], names) == (b.id, a.id)
async def test_timeout_returns_none(fake_service_sleeping(20)): assert await rank_for_mood(...) is None
async def test_not_enabled_returns_none(fake_service_raising(OpenAINotEnabledException())): ...
async def test_sends_at_most_100_candidates(recording_service): assert recording_service.message.count("\n") + 1 == 100
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/unit_tests/planner/test_ai_mood.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement `rank_for_mood`** and the prompt. The prompt says to return JSON `{"recipe_ids": [...]}`, best match first, using only listed ids.

- [ ] **Step 4: Run and verify pass**

Run: `uv run pytest tests/unit_tests/planner -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add mealie/planner tests/unit_tests/planner
git commit -m "feat(planner): rank recipes by free-text mood with AI"
```

---

### Task 9: Daily convenience job

**Files:**
- Create: `mealie/planner/services/daily.py`
- Modify: `mealie/app.py` (add `planner_daily` to `SchedulerRegistry.register_daily(...)`)
- Test: `tests/integration_tests/planner/test_planner_daily.py`

**Interfaces:**
- Consumes: Task 5 repos; Mealie `ShoppingListService.bulk_create_items`, `ShoppingListItemCreate(shopping_list_id, note, quantity)`.
- Produces: `planner_daily(today: date | None = None) -> None`, which runs over every household with planner settings:
  1. Past `convenience` days with an item and `consumed=False`: `stock = max(0, stock − units)`, `consumed=True`.
  2. Items where `stock − future reserved units < min_stock`: add `note=item.name`, `quantity=min_stock − (stock − reserved)` to `settings.shopping_list_id` or the household's first list, unless an unchecked item with the same note exists. No list → skip.

- [ ] **Step 1: Write the failing tests**

```python
def test_consumes_past_convenience_days_once(unique_user):
    planner_daily(date(2026, 12, 10))
    planner_daily(date(2026, 12, 10))
    assert item.stock == 2  # started at 3, one unit used on 12-09


def test_low_stock_added_once_to_shopping_list(unique_user): ...
def test_no_shopping_list_is_skipped(unique_user): ...
```

- [ ] **Step 2: Run and verify failure**

Run: `uv run pytest tests/integration_tests/planner/test_planner_daily.py -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement `planner_daily`** with `session_context()` and register it in `mealie/app.py`.

- [ ] **Step 4: Run and verify pass**

Run: `uv run pytest tests/integration_tests/planner -v && mise run py:check`
Expected: PASS (format, lint, mypy and the full backend suite)

- [ ] **Step 5: Commit**

```bash
git add mealie/planner mealie/app.py tests/integration_tests/planner
git commit -m "feat(planner): add daily convenience stock job"
```

---

### Task 10: Frontend API client, translations, navigation, Plan screen

**Files:**
- Create: `frontend/app/lib/api/user/smart-planner.ts`, `frontend/app/lang/messages/smart-planner/en-US.json`, `de-DE.json`, `frontend/app/pages/household/smart-planner/index.vue`, `frontend/app/components/Domain/SmartPlanner/SmartPlannerCalendar.vue`, `SmartPlannerDayDialog.vue`, `SmartPlannerGenerateDialog.vue`, `SmartPlannerMoodDialog.vue`
- Modify: `frontend/app/lib/api/client-user.ts` (`this.smartPlanner = new SmartPlannerApi(requests)`), `frontend/app/components/Layout/DefaultLayout.vue` (nav entry after the meal planner: icon `$globals.icons.calendarMultiselect`, title `smart-planner.title`, `to: "/household/smart-planner"`, `restricted: true`), `frontend/app/lang/locales/en-US.ts` and `de-DE.ts` (`"smart-planner": smartPlannerEnUS` merged into the returned object)
- Test: `frontend/app/components/Domain/SmartPlanner/SmartPlannerCalendar.test.ts`

**Interfaces:**
- Consumes: generated types from Tasks 6–7.
- Produces: `SmartPlannerApi` with typed methods for every route in Tasks 6–7 (`getPlan(from, to)`, `generate(body)`, `shuffle(body)`, `patchDay(date, body)`, `suggestions(date, filters)`, `searchRecipes(filters)`, plus CRUD helpers per config resource). Translation keys live under `smart-planner.*`; German strings are written by hand.

- [ ] **Step 1: Write the failing test**

```ts
it("renders one cell per day with kind label, recipe name, portions and lock icon", () => {
  const w = mount(SmartPlannerCalendar, { props: { days: sampleWeek } });
  expect(w.findAll("[data-test=planner-day]")).toHaveLength(7);
  expect(w.find("[data-test=planner-day-2026-12-11]").text()).toContain("Takeout");
  expect(w.find("[data-test=planner-day-2026-12-07] [data-test=lock-icon]").exists()).toBe(true);
});
```

- [ ] **Step 2: Run and verify failure**

Run: `cd frontend && pnpm vitest run app/components/Domain/SmartPlanner`
Expected: FAIL (component missing)

- [ ] **Step 3: Implement** the API client, translation files, nav entry, the Plan page (month/week toggle, a day list below Vuetify's `md` breakpoint) and the three dialogs. The Mood dialog shows a notice when the response has `aiFallback`.

- [ ] **Step 4: Verify**

Run: `mise run ui:check`, then `mise run py` + `mise run ui` and click through generate → swap → lock → shuffle in the browser.
Expected: tests and lint pass; locked days survive shuffle; German UI shows German strings.

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "feat(planner): add Smart Planner plan screen"
```

---

### Task 11: Find a recipe and shared filter panel

**Files:**
- Create: `frontend/app/composables/use-smart-planner-filters.ts`, `frontend/app/composables/use-smart-planner-filters.test.ts`, `frontend/app/components/Domain/SmartPlanner/SmartPlannerFilterPanel.vue`, `frontend/app/pages/household/smart-planner/find.vue`
- Modify: `SmartPlannerDayDialog.vue` (embed the filter panel in swap-recipe)

**Interfaces:**
- Produces: `useSmartPlannerFilters()` → `{ selected: Ref<Record<Dimension | "effort", string[]>>, favoritesOnly: Ref<boolean>, toggle(dim, value), clear(), toRequest(): PlannerFilters }`.

- [ ] **Step 1: Write the failing test**

```ts
it("groups chips per dimension and builds the request", () => {
  const f = useSmartPlannerFilters();
  f.toggle("cuisine", "korean"); f.toggle("cuisine", "japanese"); f.toggle("flavor", "spicy"); f.toggle("effort", "fast");
  expect(f.toRequest()).toEqual({ cuisine: ["korean", "japanese"], mood: [], flavor: ["spicy"], efforts: ["fast"], favoritesOnly: false });
  f.toggle("cuisine", "korean");
  expect(f.toRequest().cuisine).toEqual(["japanese"]);
});
```

- [ ] **Step 2: Run and verify failure**

Run: `cd frontend && pnpm vitest run app/composables/use-smart-planner-filters.test.ts`
Expected: FAIL (module missing)

- [ ] **Step 3: Implement** the composable, the panel (chip groups loaded from tag dimensions, plus effort and favorites) and the Find page with "Add to plan on <date>" (calls `patchDay` with the recipe and `locked: true`).

- [ ] **Step 4: Verify**

Run: `mise run ui:check`; in the browser, combine filters on Find and in the swap dialog.
Expected: PASS; results match the selected filters.

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "feat(planner): add recipe finder with combined filters"
```

---

### Task 12: Attendance, rules, convenience and settings screens

**Files:**
- Create: `frontend/app/pages/household/smart-planner/{attendance,rules,convenience,settings}.vue`, `frontend/app/components/Domain/SmartPlanner/SmartPlannerRuleEditor.vue`, `SmartPlannerRecipeProfileTable.vue`, `SmartPlannerMemberEditor.vue`
- Test: `frontend/app/components/Domain/SmartPlanner/SmartPlannerRuleEditor.test.ts`

**Interfaces:**
- Produces: `SmartPlannerRuleEditor` emits `update:rrule` from presets:
  - every weekday → `FREQ=WEEKLY;BYDAY=FR`
  - every N weeks → `FREQ=WEEKLY;INTERVAL=N;BYDAY=FR`
  - nth weekday of the month → `FREQ=MONTHLY;BYDAY=2WE`
  - last weekday of the month → `FREQ=MONTHLY;BYDAY=-1WE`
  - one-off date → `FREQ=DAILY;COUNT=1` with `startDate` set to that date

- [ ] **Step 1: Write the failing test**

```ts
it.each([
  [{ preset: "weekly", weekday: "FR" }, "FREQ=WEEKLY;BYDAY=FR"],
  [{ preset: "everyNWeeks", weekday: "MO", interval: 2 }, "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO"],
  [{ preset: "monthlyNth", weekday: "WE", nth: 2 }, "FREQ=MONTHLY;BYDAY=2WE"],
  [{ preset: "monthlyLast", weekday: "WE" }, "FREQ=MONTHLY;BYDAY=-1WE"],
  [{ preset: "once" }, "FREQ=DAILY;COUNT=1"],
])("builds %o", (input, rrule) => expect(buildRrule(input)).toBe(rrule));
```

- [ ] **Step 2: Run and verify failure**

Run: `cd frontend && pnpm vitest run app/components/Domain/SmartPlanner/SmartPlannerRuleEditor.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement** the four pages. Rules show the preview from `GET /rules/{id}/preview`. The settings page hides admin-only sections when the user lacks `canManageHousehold` / `canOrganize`. The recipe profile table saves in bulk and highlights recipes flagged `missing_servings`.

- [ ] **Step 4: Verify**

Run: `mise run ui:check`; in the browser, set a weekday pattern, add a "last Wednesday" rule and check its preview, adjust convenience stock, then regenerate the plan and see the changes.
Expected: PASS; the plan reflects every change.

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "feat(planner): add attendance, rules, stock and settings screens"
```

---

### Task 13: Image build and Unraid docs

**Files:**
- Create: `.github/workflows/planner-image.yml`, `docs/docs/documentation/smart-planner.md`

**Interfaces:**
- Produces: on a push of tag `v*-planner.*` or a manual run, the workflow runs the backend and frontend tests, then builds `docker/Dockerfile` and pushes `ghcr.io/${{ github.repository_owner }}/mealie-planner:<tag>` and `:latest` using `GITHUB_TOKEN` with `packages: write`.
- The doc covers: installing on Unraid (Mealie Community Apps template, repository field set to the GHCR image, port 9000, `/app/data`), switching an existing Mealie install (back up first), the OIDC variables from spec §8 and the group AI provider for mood ranking, and the upstream merge routine (`git fetch upstream --tags && git merge vX.Y.Z`, then `mise run py:check && mise run ui:check` before tagging).

- [ ] **Step 1: Build locally**

Run: `docker build -f docker/Dockerfile -t mealie-planner:dev .`
Expected: build succeeds.

- [ ] **Step 2: Smoke test**

Run: `docker run --rm -p 9000:9000 -v planner-test:/app/data mealie-planner:dev`, sign in, open Household › Smart Planner, generate a week.
Expected: plan appears; the Mealie meal planner shows the same dinners.

- [ ] **Step 3: Add the workflow and doc; push a test tag**

Run: `git tag v3.32.0-planner.1 && git push origin planner --tags`, then `gh run watch`.
Expected: workflow green; image visible under the fork's packages.

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/planner-image.yml docs/docs/documentation/smart-planner.md
git commit -m "ci(planner): build and publish image; document Unraid setup"
```
