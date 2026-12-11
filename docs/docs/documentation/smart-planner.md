# Smart Planner

The Smart Planner is a fork of Mealie that plans your dinners 1–12 weeks or 1–12 months ahead. It knows who is home on which day, which days you eat out or order in, which days you are too lazy to cook, what convenience food is in stock, and which recipes you have made lately. It cooks in batches so leftovers cover the following days without spoiling. It fills Mealie's meal planner with the result, so everything keeps working in the normal planner.

The fork is published as a Docker image: `ghcr.io/w4termelon/mealie-planner:latest`.

## Install

The image is a plain Docker image and takes the same settings as Mealie's own image: port `9000` and a data volume at `/app/data`. SQLite is the default database; PostgreSQL works as in upstream Mealie.

```bash
docker pull ghcr.io/w4termelon/mealie-planner:latest
docker run -d --name mealie-planner -p 9000:9000 -v mealie-data:/app/data ghcr.io/w4termelon/mealie-planner:latest
```

With Docker Compose or a NAS app template made for Mealie, only swap the image name for `ghcr.io/w4termelon/mealie-planner:latest`.

## Switch an existing Mealie install

1. Back up `/app/data` (or create a backup in Mealie under Admin › Backups and copy it somewhere safe).
2. Change the image to `ghcr.io/w4termelon/mealie-planner:latest` and restart.

The migrations only add `planner_*` tables. Existing data is not touched.

## Sign-in with OIDC

The fork uses Mealie's own OIDC settings.

| Variable | Purpose |
|---|---|
| `OIDC_AUTH_ENABLED` | Turns OIDC sign-in on |
| `OIDC_CONFIGURATION_URL` | The provider's `.well-known/openid-configuration` URL |
| `OIDC_CLIENT_ID` | Client ID registered at the provider |
| `OIDC_CLIENT_SECRET` | Client secret registered at the provider |
| `OIDC_USER_GROUP` | Provider group whose members may sign in |
| `OIDC_ADMIN_GROUP` | Provider group whose members become admins |
| `OIDC_AUTO_REDIRECT` | Skip the login page and go straight to the provider |
| `OIDC_PROVIDER_NAME` | Label on the sign-in button |

New OIDC users land in `DEFAULT_GROUP` / `DEFAULT_HOUSEHOLD`. An admin moves them to the right household.

## AI mood ranking (optional)

Mood ranking uses the AI provider configured in Mealie, not environment variables.

1. Open Group settings › AI providers and enter the base URL, model and API key. A local OpenAI-compatible server works through the base URL.
2. In the household's Smart Planner settings, turn on the AI mood option.

It stays off unless a provider is configured and the setting is on. If the AI fails or times out, the planner falls back to mood tags.

## First-time setup

1. **Members**: every account in the household is a member already; set portion factors, and add guests without an account (for example children) by typing a name. Members linked to an account cannot be deleted; switch them off instead.
2. **Attendance**: mark who is home for dinner on each weekday.
3. **Rules**: add recurring eat-out, takeout or delivery rules, for example delivery every Friday or eating out on the last Wednesday of the month.
4. **Tag groups**: group your recipe tags into cuisines, moods and flavors; members can love, like, dislike or never want a tag.
5. **Recipe settings**: check servings, shelf life, batch suitability and effort for your recipes.
6. **Convenience stock**: list the frozen pizza and other convenience food you keep for lazy days.
7. **Generate**: pick a start date and a length (1–12 weeks or months) and generate. Lock the days you want to keep. Later changes to attendance, rules, moods, members or settings re-plan the unlocked days from today on automatically; past days are never changed.

## Updating from upstream Mealie

1. Merge the upstream release:

    ```bash
    git fetch upstream --tags
    git merge vX.Y.Z
    ```

2. If the release adds database migrations, Alembic now has two heads: upstream's newest migration and the planner's. Join them with a merge revision and commit it:

    ```bash
    mise exec -- uv run alembic --config mealie/alembic/alembic.ini heads
    mise exec -- uv run alembic --config mealie/alembic/alembic.ini merge heads -m "merge upstream vX.Y.Z and planner heads"
    git add mealie/alembic/versions
    git commit -m "chore(planner): merge alembic heads after vX.Y.Z"
    ```

    Never change the `down_revision` of the planner migration to put it after the new upstream migrations: installs that already applied it would then have a revision history Alembic can't follow.

3. Check, tag and push:

    ```bash
    mise run py:check && mise run ui:check
    git tag vX.Y.Z-planner.N
    git push origin planner --tags
    ```

Pushing a `v*-planner.*` tag runs the backend and frontend tests, then builds and pushes `ghcr.io/w4termelon/mealie-planner:vX.Y.Z-planner.N` and `:latest`. A manual run of the workflow pushes `:dev-<short sha>` only.
