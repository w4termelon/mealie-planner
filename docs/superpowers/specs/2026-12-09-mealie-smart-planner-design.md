# Mealie Smart Planner — Design Spec

Date: 2026-12-09
Status: Implemented (v3.32.0-planner.3). Updated after the build to describe what was built.
Base: fork of [mealie-recipes/mealie](https://github.com/mealie-recipes/mealie), branch `mealie-next`, release v3.32.0 (AGPL-3.0)

## 1. Goal

A self-hosted meal planner for one or more households that decides, weeks to months ahead, what to cook on which day, how much to cook, and when not to cook at all. It runs as a single Docker container, signs users in through an OIDC provider, and keeps recipes, planning and shopping in one app.

Success means: a household admin enters who is home, the eat-out rules and lazy days once; the planner then produces a dinner plan where batch-cooked food covers the following days without spoiling and without being wasted on takeout or away days, using recipes that suit whoever is home.

## 2. Requirements

| # | Requirement | Source |
|---|---|---|
| R1 | Favorite recipes | Mealie (existing) |
| R2 | Mood-based recommendations: mood tags, plus optional free-text mood ranked by an AI model | New |
| R3 | Flavor profile: flavor tags on recipes plus per-person preferences | New |
| R4 | Prep effort filter: fast, normal, elaborate | New (derived from Mealie times) |
| R5 | Kitchen style: German, Asian, Chinese, Taiwanese, Korean, Japanese, Turkish, etc. | Mealie tags + new tag grouping |
| R6 | All filters combinable | New |
| R7 | Plan horizon of 1–12 weeks or 1–12 months | New |
| R8 | Attendance: nobody home, part of the household home (less food), lazy days | New |
| R9 | Eat-out / takeout days: recurring rules (e.g. every Friday, last Wednesday of the month) and one-off days | New |
| R10 | Automatic portion sizing so a meal covers 2–3 days without spoiling across takeout or away days | New |
| R11 | Family group with shared access | Mealie (existing) |
| R12 | Single Docker container | Mealie (existing) |
| R13 | OIDC authentication | Mealie (existing) |
| R14 | Multiple households sharing one recipe collection, each with its own plan | Mealie (existing) |

### Decisions taken during design

- **Approach:** fork Mealie and add the planner inside it (one app, one UI). A separate companion app was rejected because it splits work across two UIs; building from scratch was rejected as roughly 3–5 times the up-front effort.
- **Meal slots:** dinner only.
- **Flavor:** flavor tags on recipes, plus per-member preferences (love / like / dislike / never).
- **Mood:** mood tags; optional free-text mood sent to an AI model (off unless configured).
- **Lazy days:** covered by leftovers, otherwise by convenience food (frozen pizza, YouCook, Frosta, …) with a simple stock count.
- **Portions:** per-member portion factor; per-recipe shelf life and batch suitability.
- **Plan lifecycle:** generate a draft, lock individual days, recalculate only unlocked days when inputs change.

### Out of scope

Breakfast and lunch slots, nutrition tracking, allergy management beyond the "never" preference, tracking frozen surplus from batch cooking, full end-to-end browser tests, UI languages other than English and German, native mobile apps.

## 3. Fork structure

- Fork `mealie-next` at v3.32.0. The planner was built on branch `planner` and merged into the fork's `mealie-next`; later changes go through pull requests against `mealie-next`. Upstream releases are merged into the fork.
- Backend code lives in its own package `mealie/planner/` (models, schemas, repositories, services, routes). Changes to existing Mealie files are limited to one-line registrations: `mealie/routes/__init__.py` (router import and include), `mealie/db/models/_all_models.py` (model import), `mealie/app.py` (daily job), and on the frontend `app/lib/api/client-user.ts` (API client), `app/components/Layout/DefaultLayout.vue` (nav entry) and `app/lang/locales/en-US.ts` / `de-DE.ts` (planner message files).
- All new tables are prefixed `planner_` and created by the fork's own Alembic migrations. No existing Mealie table or column is altered.
- Frontend pages live under `frontend/app/pages/household/smart-planner/` with components under `frontend/app/components/Domain/SmartPlanner/`, plus one new navigation entry. Mealie's existing pages under `household/mealplan/` stay unchanged.
- Upstream release, publishing, translation-sync and dependency-bot workflows are disabled in the fork, and so is Mealie's PR title and template lint. Mealie's backend and frontend test workflows stay on.
- Commits must not name Claude as author or co-author. `dev/scripts/check_claude_attribution.sh` enforces this as a pre-commit `commit-msg` hook and as a PR CI job that checks the pull request's own commits.

### What is reused from Mealie

| Need | Mealie feature used |
|---|---|
| Recipes, images, URL import, favorites, ratings | `RecipeModel` (`favorited_by`, `rating`, `last_made` per household) |
| Households, members, permissions | Groups and households (Mealie v2+) |
| Cuisine, mood and flavor labels | Mealie tags (group-scoped) |
| Prep effort | `prep_time_seconds` / `total_time_seconds` |
| Servings for scaling | `recipe_servings` |
| Plan output | `GroupMealPlan` entries (`entry_type = "dinner"`, `recipe_scale`) |
| Shopping list | Mealie household shopping lists |
| AI | Mealie's existing OpenAI-compatible service (`mealie/services/openai`) |
| Recurrence rules | `python-dateutil` `rrule`, already a Mealie dependency |
| Daily jobs | Mealie's scheduler service |
| OIDC | Mealie's built-in OIDC settings |

## 4. Data model

Group-scoped tables (shared by all households in a Mealie group):

**planner_tag_dimension**
- `tag_id` (FK `tags.id`, primary key)
- `dimension`: `cuisine` | `mood` | `flavor`

**planner_recipe_profile** — one row per recipe; a missing row means defaults
- `recipe_id` (FK `recipes.id`, primary key)
- `effort_override`: `fast` | `normal` | `elaborate` | null (null means derive from time)
- `keeps_days`: int, default 3
- `batch_friendly`: bool, default true

Household-scoped tables (every row carries `household_id`; access is limited to members of that household):

**planner_member**
- `id`, `household_id`, `name`
- `user_id` (FK `users.id`, nullable, so members without a login are possible)
- `portion_factor`: float, default 1.0
- `active`: bool
- Every account in the household is a member: any planner request adds a member, named after the account and linked to it, for each account no member is linked to. An account links to one member at most. A member linked to an account of the household can be switched off but not deleted or unlinked, since it would be added again.

**planner_member_preference**
- `member_id`, `tag_id`, `level`: `love` | `like` | `dislike` | `never`
- unique (`member_id`, `tag_id`)

**planner_attendance_pattern**
- `member_id`, `weekday` (0 = Monday), `home`: bool
- A missing row means home.

**planner_attendance_exception**
- `id`, `member_id`, `date_from`, `date_to` (inclusive), `home`: bool

**planner_eat_out_rule**
- `id`, `household_id`, `kind`: `eat_out` | `takeout` | `delivery`
- `rrule`: RFC 5545 RRULE string (e.g. `FREQ=WEEKLY;BYDAY=FR`, `FREQ=MONTHLY;BYDAY=-1WE`)
- `start_date`, `end_date` (nullable), `active`, `label`

**planner_day_override**
- `household_id`, `date`, `kind`: `lazy` | `eat_out` | `takeout` | `delivery` | `cook`, `note`
- unique (`household_id`, `date`)

**planner_mood_period**
- `id`, `household_id`, `date_from`, `date_to`
- `mood_tag_ids`: list of tag ids
- `ai_prompt`: text, nullable
- `ai_ranking`: JSON list of recipe ids, nullable (cached result, so regeneration is repeatable)

**planner_convenience_item**
- `id`, `household_id`, `name`, `brand`
- `feeds`: float (how many portions one unit covers)
- `stock`: int, `min_stock`: int

**planner_plan_day**
- `household_id`, `date` (unique together)
- `kind`: `cook` | `leftovers` | `convenience` | `eat_out` | `takeout` | `delivery` | `nobody_home` | `no_match`
- `recipe_id` (nullable)
- `cooked_on` (date, for `leftovers`)
- `portions`: float (sum of portion factors of members home)
- `recipe_scale`: float (for `cook`)
- `convenience_item_id` (nullable; null on a `convenience` day means "buy convenience food")
- `convenience_units`: int
- `consumed`: bool (convenience stock already deducted)
- `locked`: bool
- `source`: `generated` | `manual`
- `mealplan_entry_id` (FK `group_meal_plans.id`, nullable)
- `seed`: int (random seed of the run that produced it)

**planner_household_settings**
- `household_id` (primary key)
- `default_horizon_weeks`: int, default 4
- `variety_window_days`: int, default 14
- `max_batch_days`: int, default 3
- `effort_by_weekday`: JSON, default Mon–Fri `[fast, normal]`, Sat–Sun `[fast, normal, elaborate]`
- `ai_mood_enabled`: bool, default false
- `shopping_list_id` (FK, nullable; null means the household's first shopping list)

### Mapping plan days to Mealie meal plan entries

| `kind` | Mealie `GroupMealPlan` entry (entry_type `dinner`) |
|---|---|
| `cook` | recipe entry with `recipe_scale` |
| `leftovers` | title "Leftovers: <recipe name>", no recipe linked (avoids double-counting ingredients on the shopping list) |
| `convenience` | title "<item name>", or "Buy convenience food" if no item |
| `eat_out` / `takeout` / `delivery` | title "Eat out" / "Takeout" / "Delivery" plus rule label or note |
| `no_match` | title "Planner: no matching recipe" |
| `nobody_home` | no entry, unless the day has a note (see below) |

A day's note is stored as the text of its Mealie entry. A day without an entry that gets a note receives an entry whose title is the note, because Mealie requires a recipe or a title on every entry. Clearing that note removes the entry; the day stays locked.

Titles are localized: they are written in the language of the user whose request planned the day (Mealie's `Accept-Language`, falling back to English), from the planner's own backend strings in `mealie/planner/lang/` (`en-US`, `de-DE`). The English titles above are the `en-US` strings. Drift detection accepts the fixed title parts of every bundled language.

Entries are created under the user who triggered generation. Entries created by the daily job use the household's first member with household-manage permission.

## 5. Plan generator

The generator is a pure function in `mealie/planner/engine/`:

```
generate(days, members, attendance, rules, overrides, moods, recipes, profiles,
         preferences, convenience, settings, locked_days, history, seed) -> list[PlanDay]
```

It performs no database or network access. The service layer loads the inputs, calls it, and writes the result in a single transaction.

### Step 1 — classify each day

For each date that is not locked:

1. `portions` = sum of `portion_factor` over active members home that day (weekly pattern, then exceptions; on overlap the most recently created exception wins).
2. If `portions == 0` → `nobody_home`.
3. Else, if a day override exists → its kind (`lazy`, `eat_out`, `takeout`, `delivery`, `cook`).
4. Else, if an active eat-out rule hits the date → `eat_out`, `takeout` or `delivery`.
5. Else → normal food day.

### Step 2 — cook days and leftover coverage

Walk the days in order. A food day (normal, `lazy` or forced `cook`) that is not yet covered by leftovers needs food:

- A **normal** or **forced-cook** day becomes a `cook` day.
- A **lazy** day that is not covered goes to step 3.

After a recipe is chosen for a cook day (step 4), the following days are covered as `leftovers` while all of these hold:

- the day is a normal or lazy food day (not forced-cook, not locked to something else);
- `date - cook_date < keeps_days` (calendar days, so eat-out and away days still use up shelf life);
- the number of food days covered, including the cook day, is at most `max_batch_days`;
- the recipe is `batch_friendly` (otherwise it covers the cook day only).

Days that are not food days (`eat_out`, `takeout`, `delivery`, `nobody_home`) are skipped and never receive leftovers, but they still count against shelf life.

### Step 3 — uncovered lazy days

Pick the convenience item with the most unreserved stock where `stock - reserved >= ceil(portions / feeds)`; ties go to name order. Reserve those units. If no item qualifies, the day is `convenience` with no item ("buy convenience food").

### Step 4 — recipe choice for a cook day

Let *span* be the days this cook day would cover and *people* be the members home on any day in the span.

Hard filters (a recipe is excluded if any applies):

- it has a tag one of the *people* marks `never`;
- it was cooked (`last_made` for this household) or planned within `variety_window_days`;
- its `keeps_days` is shorter than the span needs;
- its effort is not allowed on the cook day's weekday. Effort is `effort_override`, else derived from `total_time_seconds` (falling back to `prep_time_seconds`): under 30 min → `fast`, 30–60 min → `normal`, over 60 min → `elaborate`, no time → `normal`;
- it fails the active filter set for the run (optional; same filter model as the Find a recipe screen).

Score:

| Signal | Points |
|---|---|
| Favorited by any of the *people* | +3 |
| Rating | +0.5 × rating (0–5) |
| Per person among *people* who loves a tag on it | +2 |
| Per person who likes a tag on it | +1 |
| Per person who dislikes a tag on it | −2 |
| Matches a mood tag active on the cook day | +3 |
| Days since last made | +min(days / 30, 1) |

If an AI ranking is cached for the day's mood period, the mood-tag points are replaced by `3 × (1 - rank / len(ranking))` for ranked recipes, and 0 for unranked ones.

Selection: take the top 5 by score and pick one with a random generator seeded from `seed`, weighted by score after shifting all five to positive. The same seed with the same inputs always gives the same plan; **Shuffle** uses a new seed. If no recipe survives the filters for the full span, the span is shortened by one food day and the filters run again, down to a span of one day. Only then does the day become `no_match`, and the walk continues.

As the walk proceeds, each chosen recipe is added to the in-run history so the variety window applies within the plan as well.

### Step 5 — portions and scale

`recipe_scale = (portions of cook day + portions of covered leftover days) / recipe_servings`, rounded to the nearest 0.25 with a minimum of 0.25. If `recipe_servings` is 0, `recipe_scale = 1.0` and the recipe is flagged as missing servings.

### Recalculation

Any change to attendance, rules, overrides, moods, members, preferences or settings triggers regeneration from the change date (or today, if later) to the end of the existing plan. This applies to unlocked days only. A locked `cook` day keeps its recipe; its coverage, portions and scale are still recomputed. A locked non-cook day is left untouched.

Before regenerating, the service compares each linked Mealie entry with the plan day. If a user changed or deleted that entry in Mealie's own planner, the plan day is set to `locked = true, source = manual` and mirrors the user's change: a changed recipe becomes a `cook` day with that recipe; a changed title is kept; a deleted entry clears `mealplan_entry_id` and is not recreated.

### AI mood

When AI mood is enabled and a mood period has an `ai_prompt`, the service sends Mealie's OpenAI service the prompt plus up to 100 candidate recipes that passed the hard filters (names and tag names only) and asks for a ranked list of recipe ids. The result is stored in `ai_ranking`. On error, invalid output or a 15-second timeout, the period falls back to mood tags and the UI shows a notice.

### Daily job

Registered with Mealie's scheduler and run once a day:

1. For past `convenience` days that are not `consumed`: subtract the units from stock and set `consumed`.
2. For each convenience item where `stock - future reservations < min_stock`: add it to the household's shopping list, unless an unchecked item with the same name is already on it.

## 6. API

All routes live under `/api/households/smart-planner/`, use the current user's household, and follow Mealie's controller and permission patterns. Settings, members and preferences require the permission Mealie already uses to guard household settings. Tag dimensions and recipe profiles require Mealie's organizer permission.

- `GET/PUT settings`
- `CRUD members`, `PUT members/{id}/preferences`
- `GET/PUT attendance/pattern`, `CRUD attendance/exceptions`
- `CRUD rules`, `GET rules/{id}/preview?count=5`
- `GET/POST overrides`, `DELETE overrides/{date}` (one override per date; posting replaces the date's existing override)
- `CRUD moods`
- `CRUD convenience`, `POST convenience/{id}/adjust`
- `GET plan?from=&to=`
- `POST plan/generate` (body: `from`, `to`, optional `filters`, optional `seed`)
- `POST plan/shuffle` (body: `from`, `to`)
- `PATCH plan/{date}` (swap recipe, lock/unlock, note)
- `GET plan/{date}/suggestions` (ranked candidates with the same scoring)
- `GET recipes/search` (combined dimension and effort filters)
- Group level: `GET/PUT /api/groups/smart-planner/tag-dimensions` and `GET/PUT /api/groups/smart-planner/recipe-profiles` (PUT saves the whole list)

## 7. Screens

All screens live under **Household › Smart Planner**, are built with Vuetify 4 and Mealie's existing components, and work on a phone.

1. **Plan** — month or week grid on desktop, day list on phone. Each day shows its kind, recipe and photo, members home, portions and lock state. Toolbar: Generate (1–12 weeks or months), Shuffle, Mood (date range, mood tags, optional AI text). Tapping a day opens swap recipe (ranked suggestions with filters), lock/unlock, set lazy / eat out / takeout / force cook, and note.
2. **Find a recipe** — filter chips grouped by cuisine, mood, flavor, effort and favorites. Within a group, chips are OR; across groups they are AND. Results show as recipe cards with "Add to plan on <date>". The same filter panel is reused in the swap dialog.
3. **Attendance** — member × weekday grid; list of exceptions with date ranges.
4. **Eat-out rules** — presets (every weekday, every N weeks, nth or last weekday of the month, one-off date), each with a preview of the next 5 dates.
5. **Convenience stock** — list with +/− buttons, minimum stock and feeds.
6. **Settings** (household admins) — members (portion factor, linked account, taste preferences); tag dimensions; recipe profile table (shelf life, batch friendly, effort override, missing-servings flag, editable in bulk); household settings (max batch days, variety window, effort per weekday, AI on/off, target shopping list).

New UI strings are added for `en-US` and `de-DE`; other locales fall back to English.

## 8. Deployment

- A GitHub Actions workflow in the fork runs on tags `v*-planner.*`. It runs the backend tests (SQLite and PostgreSQL) and the frontend tests, then builds `docker/Dockerfile` and pushes the public image `ghcr.io/w4termelon/mealie-planner:<mealie-version>-planner.<n>` plus `latest`.
- The image is a plain Docker image with the same settings as Mealie's: port 9000 and the `/app/data` volume. Any Docker host, Docker Compose file or NAS app template made for Mealie works by swapping the image name. SQLite by default; PostgreSQL optional.
- Existing Mealie installs can switch images in place; the fork's migrations only add tables. Back up `/app/data` first.
- OIDC uses Mealie's settings: `OIDC_AUTH_ENABLED`, `OIDC_CONFIGURATION_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_USER_GROUP`, `OIDC_ADMIN_GROUP`, `OIDC_AUTO_REDIRECT`, `OIDC_PROVIDER_NAME`. New OIDC users land in `DEFAULT_GROUP` / `DEFAULT_HOUSEHOLD`; an admin moves them to the right household.
- AI mood uses the group's AI provider configured in Mealie (Group settings › AI providers: base URL, model, API key; a local OpenAI-compatible server works through the base URL). It stays off unless a provider is configured and `ai_mood_enabled` is on.

## 9. Error handling

| Situation | Behavior |
|---|---|
| Generation fails partway | Transaction rolls back; nothing saved; error shown |
| No recipe passes the filters for a cook day | Day becomes `no_match`; rest of the plan is generated |
| Recipe has no servings | Scale 1.0; recipe flagged in the recipe profile table |
| AI error, invalid output or timeout (15 s) | Fall back to mood tags; notice in UI |
| Planner-made entry edited in Mealie's planner | Day locked as `manual` and mirrors the edit |
| Invalid RRULE | Rejected at save with a validation error |
| Access to another household's planner data | 404, the same as Mealie's household scoping |

## 10. Testing

- **Engine unit tests** (pytest, no database), at minimum:
  - every Friday takeout: leftovers never land on Fridays and portions shrink accordingly
  - last Wednesday of the month in months with 4 and 5 Wednesdays
  - a week with nobody home: no batch cooking right before it
  - partial attendance reduces `portions` and `recipe_scale`
  - lazy day fallback order: leftovers, then stocked convenience item, then "buy"
  - shelf life counts calendar days across eat-out and away days
  - locked days survive recalculation; a locked cook day still recomputes scale
  - a `never` tag excludes a recipe only when that member is home in the span
  - same seed gives the same plan; a new seed changes it
  - variety window applies within one run and against `last_made`
- **API tests** in Mealie's existing `tests/` style, including household isolation.
- **Frontend tests** for the combined filter logic only (Mealie's existing frontend test setup).
- **Upstream merges:** Mealie's full test suite plus the planner tests must pass before an image is built. The image workflow enforces this.
- **Known gap:** the frontend type check (`vue-tsc`) has not been run on the planner code yet. Frontend lint and unit tests pass.

## 11. Resolved Mealie details (v3.32.0)

- **Permissions:** routes declare `dependencies=[require(Perm.HOUSEHOLD_MANAGE)]` (user flag `can_manage_household`) or `require(Perm.GROUP_ORGANIZE)` (`can_organize`), from `mealie/routes/_base/permissions.py`.
- **AI:** `OpenAIService(repos).get_response(prompt, message, response_schema=<OpenAIBase subclass>)` in `mealie/services/openai/openai.py`. Providers are stored per group (`base_url`, `model`), so local models work. It raises `OpenAINotEnabledException` when no provider is set.
- **Daily job:** `SchedulerRegistry.register_daily(...)` inside `start_scheduler()` in `mealie/app.py`.
- **Transactions:** Mealie repositories commit on every call, so the plan writer adds rows through the SQLAlchemy session directly and commits once.
