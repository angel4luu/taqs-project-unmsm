# Free demo staging runbook

## Overview

This staging environment exists for the MVP rehearsal, demonstration and training only. It holds **fictional demo data only** and must be deleted afterwards. The target cost is $0: one free Render Docker web service, one free PostgreSQL 16 database, and no cron job. Email uses the Gmail API over HTTPS. See [ADR-0014](../adr/0014-free-demo-staging.md) (Proposed), [the blueprint contract](../../specs/005-mvp-staging-release/contracts/render-blueprint.md), and [the validation steps](../../specs/005-mvp-staging-release/quickstart.md). Do not turn this into a real-data production environment.

`render.yaml` was parsed with PyYAML and checked against its contract locally. The Render CLI was unavailable; run `render blueprints validate render.yaml` during T018 before creating the Blueprint.

## Google Cloud setup and token renewal

Use the team's Gmail account. In Google Cloud, create a project, enable the Gmail API, and configure an External OAuth consent screen in **Testing** with `https://www.googleapis.com/auth/gmail.send`. Add the team account as a test user. Create a Web application OAuth client with `https://developers.google.com/oauthplayground` as an authorised redirect URI. In OAuth 2.0 Playground, enable “Use your own OAuth credentials”, authorise `gmail.send` as the team account, exchange the code, and copy the **refresh token** into the secret store. It is the long `1//…` string shown by the Playground, **not** the “expires in 604799 seconds” number. Never paste it into an issue, log or repository file.

The refresh token expires **7 days after issue** while the consent screen is in Testing. Record its issue date privately and renew before the demo if needed: repeat the Playground authorisation and exchange, update `GMAIL_API_REFRESH_TOKEN` in Render and the team machine's private env file, then test one allow-listed confirmation. Google's `invalid_grant` means the refresh token expired or was revoked. Revoke access in the Google account's third-party connections and delete the OAuth client secret at tear-down; if compromised, revoke and replace it immediately.

## Create the environment

1. From `main`, validate `render.yaml` with the Render CLI. In the Render dashboard choose **New → Blueprint**, select this repository and `main`, and review the proposed resources. Confirm both plans are free and the region is `virginia`; do not accept a paid resource.
2. Enter every dashboard secret listed below. Render sets `RENDER`, `RENDER_EXTERNAL_HOSTNAME` and `RENDER_GIT_COMMIT` itself. The Dockerfile sets `DJANGO_SETTINGS_MODULE=config.settings.production`.
3. Wait for the service to become Live. Set `API` locally to its HTTPS `onrender.com` URL and check `curl -i "$API/health/ready"` returns 200. The start script runs deploy checks, migrations and cache-table setup before gunicorn.
4. If the Blueprint rejects `plan: free` for PostgreSQL, create a **free** PostgreSQL 16 database called `crm-stg` in `virginia` in the dashboard, then connect `DATABASE_URL` to its internal connection string. Keep the web service free. Record the deviation in the rehearsal log. Do not substitute a paid database silently.

## Secrets

Every `sync: false` value is declared on the web service `crm-backend-stg` (Render ignores `sync: false` inside environment groups) and entered in its **Environment** tab, plus a private, uncommitted team-machine env file. Render prompts for them only when the Blueprint is first created; to change one later, edit it in the service's Environment tab and redeploy. Never print it or add it to git. The literal, non-secret values are in `render.yaml`.

| Variable | Source | Rotation |
|---|---|---|
| `DJANGO_SECRET_KEY` | Generate 50+ random characters on the team machine | Replace in Render and the private file; **everyone is signed out** because it signs Django sessions and JWTs |
| `DEMO_USER_PASSWORD` | Random password shared privately with demo users | Replace, then rerun `seed_demo_data` so the demo accounts receive it |
| `TURNSTILE_SECRET_KEY` | Frontend team's Cloudflare widget for the production hostname. While `TURNSTILE_DEMO_BYPASS=true` (the frontend has no widget yet) any placeholder works | Ask the frontend team to rotate; set the new value in Render, then set `TURNSTILE_DEMO_BYPASS=false` in `crm-stg-shared` |
| `GMAIL_API_CLIENT_ID` | Google Cloud OAuth Web client | Replace the client and renew the refresh token |
| `GMAIL_API_CLIENT_SECRET` | Same OAuth client | Rotate in Google Cloud and update Render and the private file |
| `GMAIL_API_REFRESH_TOKEN` | OAuth 2.0 Playground's long `1//…` token | Reauthorise in Playground before its 7-day expiry |
| `DEFAULT_FROM_EMAIL` | `Posgrado FISI (demo) <team Gmail address>` | Update if the team sender changes |
| `NOTIFICATIONS_REPLY_TO` | Team or UPG mailbox | Update when the mailbox changes |
| `EMAIL_ALLOWED_RECIPIENTS` | Comma-separated team and trained staff inboxes | Remove an inbox as soon as its owner leaves the demo |
| `CORS_ALLOWED_ORIGIN_REGEXES` | Frontend team's Vercel scope slug | Replace when the scope changes; use the narrow pattern in the blueprint contract |

The frontend team must supply the real Turnstile secret and Vercel scope slug. Keep `ASSISTANT_GEMINI_ENABLED=false`; no Gemini API key belongs in staging. Set `EMAIL_BACKEND` to the Gmail API backend and keep the allow-list populated before the service starts. Preview origins should match only the team's Vercel scope.

## Commands from a team machine

Free web services have no shell. Obtain the database's **external** connection URL in Render → database → Connections. Store it and the other staging values in an uncommitted env file in a private scratch directory outside this repository, with restrictive file permissions. Load it into the process environment without printing values, set `DJANGO_SETTINGS_MODULE=config.settings.production`, and set `DATABASE_URL` to that external URL. Set `DEMO_DATA_ALLOWED=true` for seed commands. Use the same checked-out commit as the deployed service.

```bash
set -a
. /path/outside/repo/staging.env
set +a
export DJANGO_SETTINGS_MODULE=config.settings.production
# DATABASE_URL in staging.env must be the database's external URL.
uv run python manage.py createsuperuser
uv run python manage.py seed_demo_data
uv run python manage.py seed_demo_history
uv run python manage.py train_model
uv run python manage.py run_scheduled_jobs --dry-run
uv run python manage.py run_scheduled_jobs --digest-now
uv run python manage.py run_scheduled_jobs
```

Run the digest command manually on demo days; a second run on the same day should send nothing. Run the plain scheduler to retry failed confirmations within their 24-hour window. Its output must contain counts and lead references only. Keep the private file out of shell history, backups shared outside the team, and the repository.

## Deploy and rollback

Merge to `main` only after review and green CI. Render's `checksPass` trigger waits for checks on the `main` commit. Watch the deploy log: `check --deploy --fail-level WARNING` must pass before migrations and startup; then `/health/ready` must return 200. Record commit, start and Live times in the rehearsal log. If startup or health checks fail, inspect the warnings and configuration, fix them in a reviewed commit, and let Render retain the previous healthy deploy. If necessary, use the dashboard to redeploy the previous known-good commit; verify its schema compatibility before doing so. Never roll back a migration by deleting staging records manually.

## Warming before the demo

Free services sleep when idle. About two minutes before the rehearsal or training, request `/health/ready` until it returns 200 and open the frontend portal. Perform the timed smoke test only after warming. Check the banner and the allow-listed mail flow before inviting attendees.

## Reading logs

Use Render's web-service logs for startup checks, request IDs, health failures and notification counts. Search by request or lead reference, never by printing full email bodies. Logs must not contain prospect names, addresses, phone numbers, tokens, or credentials. For registration failures, check the response status, Turnstile configuration, CORS origin, and the `core.W0xx` warning ID. The [security checklist](security-checklist.md) records the evidence without personal data.

## Reset demo data

Only this disposable demo database may be reset. Schedule a short maintenance window, verify that the external DB URL points to `crm-stg`, and confirm that no real data has been entered. **Do not use `manage.py flush`: it removes groups and catalog rows created by data migrations without rerunning those migrations.** On the team machine, with the staging environment loaded and `DATABASE_URL` set to the external URL, rebuild the disposable `public` schema and rerun all migrations:

```bash
uv run python -c 'import os, psycopg; c = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True); c.execute("DROP SCHEMA public CASCADE"); c.execute("CREATE SCHEMA public"); c.close()'
uv run python manage.py migrate --noinput
uv run python manage.py createcachetable
uv run python manage.py createsuperuser
uv run python manage.py seed_demo_data
uv run python manage.py seed_demo_history
uv run python manage.py train_model
```

Restart the web service so its workers reopen database connections, then confirm `/health/ready` and the portal. This removes smoke-test records and append-only history and restores the two role groups, seven programs, current cycle and demo users. The schema rebuild was verified locally on a disposable PostgreSQL 16 database. **Never run it against a real-data database.**

## Real data is forbidden

Do not enter, import, or upload real prospects into staging. Use only fictional or anonymized samples with consent-safe contact details. Keep real inboxes solely on the email allow-list for trained participants. The public demo form must be used with fictional names and approved test addresses. If real data appears, stop the demo, restrict access, and coordinate removal with the project lead before continuing.

## Tear-down

After training, delete the web service, database and environment group in Render. Delete the private staging env file on the team machine. Revoke the Google OAuth grant and delete the OAuth client secret; tell the frontend team that the API is gone. Confirm the Render project has no remaining billable resources and the billing total is $0. Record the date and operator in the rehearsal log. Recreating staging later starts from the Blueprint again.

## Adding a scheduled job later

An environment with a paid plan can add one `cron` service using the same image, `fromGroup: crm-stg-shared`, `DATABASE_URL`, and `python manage.py run_scheduled_jobs` every 15 minutes. This is a future change under FR-017; staging has no cron job. Keep the command idempotent and test its schedule and email allow-list before enabling it.

## Troubleshooting

| Symptom | Check and action |
|---|---|
| `Set the DJANGO_SECRET_KEY environment variable` at start | The secrets are missing on the service. Add them in `crm-backend-stg` → Environment and redeploy. |
| Startup refused with `core.W0xx` | Read the warning ID and fix the named setting in Render. Do not suppress the check; rerun deploy. |
| Health check fails or redirects unexpectedly | Check startup, migrations, `RENDER_EXTERNAL_HOSTNAME`, database connection and `/health/ready`; see the latest deploy log. |
| Browser CORS error | Compare the origin with `CORS_ALLOWED_ORIGINS` and the scope-limited preview regex; coordinate the Vercel scope with the frontend team. |
| Public registration rejects bot check | Confirm the frontend widget hostname and the real Turnstile secret; test keys are rejected on staging. |
| Gmail API returns `invalid_grant` | Refresh token expired or was revoked. Reauthorise in OAuth Playground, update both secret stores, and rerun pending confirmations. |
| No digest arrives | Check allow-list, Gmail credentials, `run_scheduled_jobs --digest-now` output, and whether today's digest was already recorded. |

## Rehearsal log

| Date | Step | Result | Follow-up |
|---|---|---|---|
| 2026-12-07 | Google Cloud setup; direct Gmail API test send | HTTP 200 | Refresh token issued this date; renew before its 7-day expiry. |
| 2026-12-07 | Blueprint created; first deploy | Failed: `DJANGO_SECRET_KEY` missing, because Render ignores `sync: false` inside env groups | Secrets added on the service's Environment tab; `render.yaml` fixed to declare them on the service. |
| 2026-12-07 | Redeploy | Live at `https://crm-backend-stg-cpyg.onrender.com` (the name without suffix belongs to another Render user). `/health/ready` 200, `/api/docs/` 200, admin banner shown, HTTP→HTTPS 301, HSTS/nosniff/DENY/COOP headers, CORS allows the Vercel origin and not others, `/api/v1/leads/` 401 without a token | Seed demo data next. |
| 2026-12-07 | Seed from a team machine (external DB URL) | Superuser created (`createsuperuser --noinput`); 2 demo users and 62 demo leads; 3 synthetic cycles (1,000 prospects each); model `20261207-1620` published (ROC AUC 0.781 on 2026-II). About 5 minutes in total over the internet | Demo bot-check bypass (C11 exception) ships next. |
