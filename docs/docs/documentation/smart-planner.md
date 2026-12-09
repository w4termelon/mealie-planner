# Smart Planner

The Smart Planner is a fork of Mealie that plans a week of dinners for you. It knows who is home on which day, which days you eat out or cook in bulk, what is in your stock, and which recipes you have made lately. It fills Mealie's meal planner with the result, so everything keeps working in the normal planner.

The fork is published as a Docker image: `ghcr.io/w4termelon/mealie-planner:latest`.

## Install on Unraid

1. In Community Applications, install the **Mealie** template.
2. Set **Repository** to `ghcr.io/w4termelon/mealie-planner:latest`.
3. Keep the defaults: port `9000` and the `/app/data` volume.
4. Apply. SQLite is the default database; PostgreSQL works as in upstream Mealie.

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

1. **Members**: add the people in your household.
2. **Attendance**: mark who is home for dinner on each weekday.
3. **Rules**: add recurring rules, for example takeout every Friday or batch cooking on Sundays.
4. **Tag groups**: group your recipe tags (moods, cuisines, "never" tags per member).
5. **Recipe settings**: check servings, shelf life and convenience items for your recipes.
6. **Generate**: pick a week and generate. Lock days you like, then recalculate.

## Updating from upstream Mealie

```bash
git fetch upstream --tags
git merge vX.Y.Z
mise run py:check && mise run ui:check
git tag vX.Y.Z-planner.N
git push origin planner --tags
```

Pushing a `v*-planner.*` tag runs the backend and frontend tests, then builds and pushes `ghcr.io/w4termelon/mealie-planner:vX.Y.Z-planner.N` and `:latest`. A manual run of the workflow pushes `:dev-<short sha>` only.
