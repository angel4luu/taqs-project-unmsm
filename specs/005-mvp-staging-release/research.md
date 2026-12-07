# Research: MVP Staging Release (005)

Render facts below come from Render's documentation, read 2026-12-07 (blueprint spec, health
checks, deploys, free plan, cron jobs, environment variables, SSH). Where the docs are silent,
the decision includes a check in [quickstart.md](quickstart.md).

## R1. Blueprint layout

- **Decision**: one `render.yaml` at the repo root with:
  - web service `crm-backend-stg`: `type: web`, `runtime: docker`, `plan: free`,
    `region: virginia`, `healthCheckPath: /health/ready`, `autoDeployTrigger: checksPass`, no
    `dockerCommand` (the Dockerfile `CMD` runs `bin/start-web.sh`);
  - cron job `crm-scheduler`: `type: cron`, `runtime: docker`, `plan: 0.5c-512mb` (the cheapest
    cron plan, $1/month minimum), `region: virginia`, `schedule: "*/15 * * * *"`,
    `dockerCommand: python manage.py run_scheduled_jobs`, `autoDeployTrigger: checksPass`;
  - database `crm-stg`: `plan: free`, `postgresMajorVersion: "16"`, `region: virginia`;
  - environment group `crm-stg-shared` with every non-secret setting and every secret
    (`sync: false`), attached to both services with `fromGroup`. `DATABASE_URL` comes from
    `fromDatabase: {name: crm-stg, property: connectionString}` on each service.
- **Rationale**: ADR-0011 as written. One group keeps the web service and the cron job on the
  same settings (FR-016). The cron job reuses the same image, so it always runs the same code.
- **Uncertainty**: the blueprint page lists paid database plans in its example and does not show
  `plan: free`. The free-plan page describes Free Postgres. Validate the file with
  `render blueprints validate render.yaml` (CLI 2.7+) or the published JSON schema before the
  rehearsal; if `free` is rejected, create the free database in the dashboard with the same name
  and region, and remove the `databases:` entry while keeping `fromDatabase`.
- **Alternatives**: separate env vars per service (drift risk); `generateValue: true` for
  `DJANGO_SECRET_KEY` (rejected: the runbook's rotation procedure is simpler when every secret
  is entered by hand with `sync: false`).

## R2. Deploy only after checks pass

- **Decision**: CI (`.github/workflows/ci.yml`) also runs on `push` to `main`, so every commit on
  `main` has GitHub checks. Both services use `autoDeployTrigger: checksPass`.
- **Rationale**: Render deploys a commit only when all its checks pass and does not deploy when
  it detects zero checks. Today CI runs on `pull_request` only, so merge commits on `main` would
  have no checks and would never deploy.
- **Alternatives**: `autoDeployTrigger: commit` (deploys failing commits); a deploy hook called
  from GitHub Actions (needs a secret in GitHub; ADR-0011 says no cloud credentials in GitHub).

## R3. Migrations, start-up and refusing unsafe settings

- **Decision**:
  - Keep `bin/start-web.sh` (migrate, createcachetable, gunicorn). On Render (`RENDER=true`,
    always set by Render) it first runs `python manage.py check --deploy --fail-level WARNING`, so
    any deployment warning stops the start and the previous version keeps serving.
  - New deployment checks in `apps/core/checks.py`, registered with `deploy=True` (they run only
    with `--deploy`), returning warnings `core.W001`… for unsafe staging settings: missing or test
    Turnstile secret, fake Turnstile verifier, no CORS origin, no allowed host, non-HTTPS
    `PORTAL_BASE_URL`, real email backend in a demo environment with an empty allow-list, and the
    assistant provider enabled without approval. Contract: [contracts/deploy-checks.md](contracts/deploy-checks.md).
- **Rationale**: FR-004/FR-006. A failing start command fails the deploy, and Render keeps the
  last successful deploy (deploy docs). `deploy=True` keeps these checks out of normal `check`,
  tests and `collectstatic` (which builds with dummy values), and CI's existing
  `check --deploy` step keeps passing because it only fails on errors.
- **Alternatives**: raising `ImproperlyConfigured` in `production.py` (breaks the image build's
  `collectstatic` and the CI deploy check); error-level checks (would break CI's deploy step,
  which has no Turnstile secret).

## R4. Allowed hosts and health checks

- **Decision**: `production.py` appends `RENDER_EXTERNAL_HOSTNAME` to `ALLOWED_HOSTS` when set.
  `SECURE_SSL_REDIRECT` stays on.
- **Rationale**: Render sets `RENDER_EXTERNAL_HOSTNAME` (`<name>.onrender.com`) on web services
  and uses that host for health checks when there is no custom domain. Health checks count 2xx
  and 3xx as healthy, so the HTTPS redirect does not break them; a new deploy that never becomes
  healthy within 15 minutes is cancelled and the old one keeps serving. Readiness must answer
  within 5 seconds.
- **Alternatives**: hard-coding the hostname (Render may suffix the name if taken).

## R5. Email on a free web service

- **Decision**: use **Brevo's free SMTP relay on port 2525** (`smtp+tls://…@smtp-relay.brevo.com:2525`),
  with a verified sender (a team or UPG mailbox) and `EMAIL_ALLOWED_RECIPIENTS` set to the team
  and trained staff mailboxes. If 2525 turns out to be blocked too, the web service keeps
  `consolemail://` and only the cron job (paid instance) gets the SMTP `EMAIL_URL`, so
  confirmations go out on the next scheduler run (2 to 17 minutes later, feature 003's retry
  window).
- **Rationale**: Render's free plan blocks outbound SMTP on ports 25, 465 and 587. The Gmail app
  password used in feature 003's validation only works on 465/587. Brevo's free tier (OQ-1's
  default) offers SMTP on 2525, so no code or dependency change is needed. The 5-second
  `EMAIL_TIMEOUT` bounds the registration delay if the port is blocked (verify in quickstart).
- **Alternatives**: an HTTP email API through django-anymail (new dependency, against V's "no
  new dependency without need"); paid web plan (cost, only for email).

## R6. Running commands on staging (seed, train, superuser)

- **Decision**: run one-off commands from the **cron job's dashboard Shell**, which opens a
  temporary instance of the latest build with the same environment group. Fallback: run them
  from a laptop with the database's external connection string as `DATABASE_URL`.
- **Rationale**: free web services have no shell, SSH or one-off jobs; the cron job's shell runs
  the latest build without running the cron command.
- **Commands** (order): `createsuperuser`, `seed_demo_data`, `seed_demo_history`, `train_model`.
  The model is stored in the database (`ia.ModelVersion.card`), so the web service sees it
  immediately. `DEMO_DATA_ALLOWED=true` and `DEMO_USER_PASSWORD` (secret) are set on staging.

## R7. Demo banner

- **Decision**: setting `DEMO_ENVIRONMENT` (env bool, default `False`; `true` on staging and in
  the local `.env.example`), a context processor `apps.core.context_processors.environment`
  exposing it, and a project template `templates/admin/base_site.html` (new `TEMPLATES[0]["DIRS"]`)
  that extends Django's and adds a banner: "Entorno de demostración: los datos son ficticios.".
- **Rationale**: FR-012. `django.contrib.admin` is listed before `apps.core`, so an app template
  would not override the admin's; a project template directory does. No custom `AdminSite`.
- **Alternatives**: reusing `DEMO_DATA_ALLOWED` (that flag permits seeding; a future environment
  might show the banner without allowing seeding, or the reverse).

## R8. CORS and bot-check hostnames

- **Decision**:
  - `CORS_ALLOWED_ORIGINS=https://posgrado-fisi-crm.vercel.app`.
  - `CORS_ALLOWED_ORIGIN_REGEXES=^https://posgrado-fisi-crm-[a-z0-9-]+-<team-slug>\.vercel\.app$`,
    with the frontend team's Vercel scope slug filled in at deploy time (Vercel preview URLs
    are `<project>-<hash>-<scope>.vercel.app` and `<project>-git-<branch>-<scope>.vercel.app`).
  - Turnstile widget hostnames: the production hostname. Previews are not registered; a preview
    can sign in and use the portal, but its registration form fails the bot check (documented).
- **Rationale**: FR-007/FR-008. The scope suffix prevents other Vercel projects from matching.
  Registering `vercel.app` in Turnstile would accept every Vercel site.
- **Who does what**: the frontend team owns the Turnstile widget (Cloudflare) and the Vercel
  project; they give the backend the secret key and the scope slug. The backend gives them the
  API URL.

## R9. Client IP behind Render's proxy

- **Decision**: keep `NUM_PROXIES=1` and verify on staging (quickstart S5): a spoofed
  `X-Forwarded-For` must not reset the login throttle, and two different networks must have
  separate throttle buckets. If both networks share a bucket, raise `NUM_PROXIES` to 2 and
  re-test.
- **Rationale**: Render's docs do not state the hop count. Throttling (ADR-0006) must key on the
  real client.

## R10. Load smoke test

- **Decision**: `tools/smoke_registration.py`, standard library only (`urllib`,
  `concurrent.futures`). It signs in with a demo staff account and posts staff quick-add
  registrations (same endpoint, same service path, `registration_staff` throttle of 120/min),
  default 60 registrations over 5 minutes with 4 workers, using `smoke.NNN@example.com` emails
  (undeliverable by design, so no email is sent). It prints count, server errors, p50/p95/max.
  Afterwards staging is reset (R11). Contract: [contracts/smoke-test.md](contracts/smoke-test.md).
- **Rationale**: the public path needs a real Turnstile token per request, which a script cannot
  get without switching staging to Cloudflare's test secret (a security setting change on the
  live environment). The staff path exercises the same view, validation, dedup and database
  writes; the Turnstile call is the only difference and is covered by the end-to-end test.
- **Alternatives**: locust or k6 (new tool for one run); temporarily using Turnstile's test
  secret (rejected above).

## R11. Database expiry and reset

- **Decision**: the runbook records the database's creation date and its expiry (creation + 30
  days, 14 days' grace). Before expiry, either upgrade the plan (decision of OQ-3's owner) or
  recreate: delete the database, sync the blueprint to recreate it, redeploy the web service
  (migrations at start), then run R6's commands. Reset after the smoke test or a bad demo:
  `python manage.py flush --noinput` followed by R6's commands.
- **Rationale**: free Postgres has no backups and only demo data, so recreation is the backup
  strategy. Target: back in under 1 hour (SC-003).

## R12. Cold starts

- **Decision**: accept spin-down (ADR-0011). Before a demo or training, open `/health/ready`
  and the portal about 2 minutes ahead. If cold starts still hurt, move the web service to
  `0.5c-512mb` (runbook step, not code).
- **Rationale**: one free service uses at most ~744 of the 750 monthly free hours even if kept
  awake, but an external pinger adds a moving part for no demo benefit.

## R13. Gemini

- **Decision**: `ASSISTANT_GEMINI_ENABLED=false` and no `GEMINI_API_KEY` on staging; the deploy
  check `core.W007` warns if it is enabled without `ASSISTANT_GEMINI_APPROVED`.
- **Rationale**: feature 006 T052 (privacy and cross-border review) is still open (FR-014).

## R14. Documentation and training

- **Decision**:
  - `docs/operations/staging-runbook.md` (English, for the team and FISI TI).
  - `docs/operations/security-checklist.md`: the checklist with a results table per run.
  - `docs/manuals/manual-personal-upg.md` and `docs/manuals/guia-director.md` (Spanish, with
    screenshots from staging, reviewed by the frontend team).
  - `docs/manuals/registro-capacitacion.md`: the training record.
  - Update `docs/architecture/overview.md` (deployment, OQ-1/OQ-2), `roadmap.md` (status) and
    `CLAUDE.md` (staging commands).
- **Rationale**: FR-020–FR-022; manuals for UPG staff are user-facing, so Spanish.
