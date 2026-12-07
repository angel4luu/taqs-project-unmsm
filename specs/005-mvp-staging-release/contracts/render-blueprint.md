# Contract: `render.yaml` (staging blueprint)

Decisions: [research.md](../research.md) R1–R6, R8, R9, R13. ADR-0011.

## Resources

| Resource | Key settings |
|---|---|
| Web service `crm-backend-stg` | `type: web`, `runtime: docker`, `plan: free`, `region: virginia`, `dockerfilePath: ./Dockerfile`, `healthCheckPath: /health/ready`, `autoDeployTrigger: checksPass`, `envVars`: `fromGroup: crm-stg-shared`, `DATABASE_URL` from `crm-stg` |
| Cron job `crm-scheduler` | `type: cron`, `runtime: docker`, `plan: 0.5c-512mb`, `region: virginia`, `schedule: "*/15 * * * *"`, `dockerCommand: python manage.py run_scheduled_jobs`, `autoDeployTrigger: checksPass`, same `envVars` as the web service |
| Database `crm-stg` | `plan: free`, `postgresMajorVersion: "16"`, `region: virginia` |
| Environment group `crm-stg-shared` | the variables below |

The file holds **no secret values**. Every row marked "dashboard" uses `sync: false`.

## Environment variables (`crm-stg-shared`)

| Variable | Value in the file | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | dashboard | 50+ random characters. Also signs JWTs (simplejwt's default), so rotating it signs everyone out |
| `DEMO_USER_PASSWORD` | dashboard | password for the seeded demo accounts |
| `TURNSTILE_SECRET_KEY` | dashboard | real widget secret from the frontend team; never a `1x…`/`2x…`/`3x…` test secret |
| `EMAIL_URL` | dashboard | `smtp+tls://<login>:<key>@smtp-relay.brevo.com:2525` (R5); empty → console (no email) |
| `EMAIL_ALLOWED_RECIPIENTS` | dashboard | comma-separated team and trained staff mailboxes (personal addresses stay out of the repo) |
| `DEFAULT_FROM_EMAIL` | dashboard | `Posgrado FISI (demo) <verified-sender>` |
| `NOTIFICATIONS_REPLY_TO` | dashboard | a team or UPG mailbox |
| `CORS_ALLOWED_ORIGINS` | `https://posgrado-fisi-crm.vercel.app` | |
| `CORS_ALLOWED_ORIGIN_REGEXES` | dashboard | `^https://posgrado-fisi-crm-[a-z0-9-]+-<scope>\.vercel\.app$` once the scope slug is known |
| `PORTAL_BASE_URL` | `https://posgrado-fisi-crm.vercel.app` | links in emails |
| `NUM_PROXIES` | `1` | verified in quickstart S5 (R9) |
| `DEMO_ENVIRONMENT` | `true` | admin banner (R7) |
| `DEMO_DATA_ALLOWED` | `true` | permits the seed commands |
| `ASSISTANT_GEMINI_ENABLED` | `false` | R13 |
| `PORT` | `10000` | gunicorn bind port, Render's default |

Set by Render, not in the file: `RENDER=true` (enables the start-up deploy check),
`RENDER_EXTERNAL_HOSTNAME` (added to `ALLOWED_HOSTS`), `RENDER_GIT_COMMIT`.

`DJANGO_SETTINGS_MODULE=config.settings.production` comes from the Dockerfile.

## Behaviour

- The web service starts with `bin/start-web.sh`: on Render, `check --deploy --fail-level WARNING`
  ([deploy-checks.md](deploy-checks.md)), then `migrate`, `createcachetable`, gunicorn. Any
  failure fails the deploy and the previous deploy keeps serving.
- Both services deploy only after every GitHub check on the `main` commit passes.
- The cron job never runs migrations; it may briefly run the new code against the old schema
  only if it deploys before the web service. `run_scheduled_jobs` touches no new columns in this
  feature, so the order does not matter here; later features that add columns used by the
  scheduler must keep migrations backward compatible.
- Validation: `render blueprints validate render.yaml` before the first sync.
