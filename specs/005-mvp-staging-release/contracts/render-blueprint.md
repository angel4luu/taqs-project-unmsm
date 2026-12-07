# Contract: `render.yaml` (staging blueprint)

Decisions: [research.md](../research.md) R1–R6, R8, R9, R13, R16. ADR-0011, ADR-0014 (proposed).

## Resources (all free)

| Resource | Key settings |
|---|---|
| Web service `crm-backend-stg` | `type: web`, `runtime: docker`, `plan: free`, `region: virginia`, `dockerfilePath: ./Dockerfile`, `healthCheckPath: /health/ready`, `autoDeployTrigger: checksPass`, `envVars`: `fromGroup: crm-stg-shared`, `DATABASE_URL` from `crm-stg`, and every "dashboard" variable below as `sync: false` |
| Database `crm-stg` | `plan: free`, `postgresMajorVersion: "16"`, `region: virginia` |
| Environment group `crm-stg-shared` | the variables below with a literal value |

No cron job (ADR-0014). The file holds **no secret values**. Every row marked "dashboard" uses
`sync: false` **on the web service**, not in the group: Render ignores `sync: false` inside
environment groups (found on the first deploy, 2026-12-07), and prompts for these values only
when the Blueprint is first created. Later changes are made in the service's Environment tab.

## Environment variables (dashboard rows on the service, literal rows in `crm-stg-shared`)

| Variable | Value in the file | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | dashboard | 50+ random characters. Also signs JWTs (simplejwt's default), so rotating it signs everyone out |
| `DEMO_USER_PASSWORD` | dashboard | password for the seeded demo accounts |
| `TURNSTILE_SECRET_KEY` | dashboard | real widget secret from the frontend team; never a `1x…`/`2x…`/`3x…` test secret |
| `EMAIL_BACKEND` | `apps.notifications.backends.GmailAPIBackend` | email over HTTPS ([gmail-api-backend.md](gmail-api-backend.md)); never the console default (`core.W009`) |
| `GMAIL_API_CLIENT_ID` | dashboard | OAuth client of the team Gmail account's Google Cloud project |
| `GMAIL_API_CLIENT_SECRET` | dashboard | |
| `GMAIL_API_REFRESH_TOKEN` | dashboard | expires after 7 days while the consent screen is in Testing; renew per runbook |
| `DEFAULT_FROM_EMAIL` | dashboard | `Posgrado FISI (demo) <team Gmail address>` |
| `NOTIFICATIONS_REPLY_TO` | dashboard | a team or UPG mailbox |
| `EMAIL_ALLOWED_RECIPIENTS` | dashboard | comma-separated team and trained staff mailboxes (personal addresses stay out of the repo) |
| `CORS_ALLOWED_ORIGINS` | `https://posgrado-fisi-crm.vercel.app` | |
| `CORS_ALLOWED_ORIGIN_REGEXES` | dashboard | `^https://posgrado-fisi-crm-[a-z0-9-]+-<scope>\.vercel\.app$` once the scope slug is known |
| `PORTAL_BASE_URL` | `https://posgrado-fisi-crm.vercel.app` | links in emails |
| `NUM_PROXIES` | `1` | verified in quickstart S5 (R9) |
| `DEMO_ENVIRONMENT` | `true` | admin banner (R7) |
| `DEMO_DATA_ALLOWED` | `true` | permits the seed commands |
| `TURNSTILE_DEMO_BYPASS` | `true` | demo exception while the frontend has no Turnstile widget (ADR-0014); set to `false` once the widget ships |
| `ASSISTANT_GEMINI_ENABLED` | `false` | R13 |
| `PORT` | `10000` | gunicorn bind port, Render's default |

Set by Render, not in the file: `RENDER=true` (enables the start-up deploy check),
`RENDER_EXTERNAL_HOSTNAME` (added to `ALLOWED_HOSTS`), `RENDER_GIT_COMMIT`.

`DJANGO_SETTINGS_MODULE=config.settings.production` comes from the Dockerfile.

## Behaviour

- The web service starts with `bin/start-web.sh`: on Render, `check --deploy --fail-level WARNING`
  ([deploy-checks.md](deploy-checks.md)), then `migrate`, `createcachetable`, gunicorn. Any
  failure fails the deploy and the previous deploy keeps serving.
- The web service deploys only after every GitHub check on the `main` commit passes.
- One-off commands, including `run_scheduled_jobs` for the digest, run from a team machine with
  the database's external connection string and the same secrets (R6).
- Validation: `render blueprints validate render.yaml` before the first sync.

## Adding a scheduled job later (not in 005)

A future environment adds a `cron` service (paid) running `python manage.py run_scheduled_jobs`
every 15 minutes with `fromGroup: crm-stg-shared`; no code changes. The runbook keeps this as a
short section (FR-017).
