# Research: MVP Staging Release (005)

Render facts below come from Render's documentation and pricing page, read 2026-12-07 (blueprint
spec, health checks, deploys, free plan, compute plans, cron jobs, environment variables, SSH).

**Guiding constraint** (team decisions, 2026-12-07): staging is a demo that only needs to be up
for a few days. It must **cost nothing**, confirmation emails must arrive **at once**, and new
code is acceptable if it works. This leads to ADR-0014 (proposed): email through the Gmail API
over HTTPS, and no cron job.

## R1. Blueprint layout

- **Decision**: one `render.yaml` at the repo root with only free resources:
  - web service `crm-backend-stg`: `type: web`, `runtime: docker`, `plan: free`,
    `region: virginia`, `healthCheckPath: /health/ready`, `autoDeployTrigger: checksPass`, no
    `dockerCommand` (the Dockerfile `CMD` runs `bin/start-web.sh`);
  - database `crm-stg`: `plan: free`, `postgresMajorVersion: "16"`, `region: virginia`;
  - environment group `crm-stg-shared` with every setting and secret (`sync: false`), including
    the Gmail API backend and its credentials, attached to the web service with `fromGroup`;
    `DATABASE_URL` from `fromDatabase: {name: crm-stg, property: connectionString}`;
  - **no cron job** (ADR-0014).
- **Rationale**: ADR-0011 minus the cron job, which has no free plan; the digest is run by hand
  (R6).
- **Uncertainty**: the blueprint page's database example lists paid plans only; the free-plan
  page describes Free Postgres. Validate with `render blueprints validate render.yaml`; if
  `free` is rejected, create the free database in the dashboard with the same name and region.
- **Alternatives**: smallest paid web plan and a cron job (no code, about $2 a week; rejected:
  must be free); `generateValue: true` for `DJANGO_SECRET_KEY` (rotation is simpler with secrets
  entered by hand).

## R2. Deploy only after checks pass

- **Decision**: CI (`.github/workflows/ci.yml`) also runs on `push` to `main`, so every commit on
  `main` has GitHub checks. The web service uses `autoDeployTrigger: checksPass`.
- **Rationale**: Render deploys a commit only when all its checks pass and does not deploy when
  it detects zero checks. Today CI runs on `pull_request` only, so merge commits on `main` would
  have no checks and would never deploy.
- **Alternatives**: `autoDeployTrigger: commit` (deploys failing commits); a deploy hook called
  from GitHub Actions (needs a secret in GitHub; ADR-0011 says no cloud credentials in GitHub).

## R3. Migrations, start-up and refusing unsafe settings

- **Decision**:
  - Keep `bin/start-web.sh` (migrate, createcachetable, gunicorn), as ADR-0011 prescribes for the
    free plan (no pre-deploy command). When `RENDER=true` (always set by Render) it first runs
    `python manage.py check --deploy --fail-level WARNING`, so any deployment warning stops the
    start and the previous version keeps serving.
  - New deployment checks in `apps/core/checks.py`, registered with `deploy=True` (they run only
    with `--deploy`), returning warnings `core.W001`… for unsafe settings: missing or test
    Turnstile secret, fake Turnstile verifier, no CORS origin, no allowed host, non-HTTPS
    `PORTAL_BASE_URL`, the assistant provider enabled without approval, a real email backend in
    a demo environment with an empty allow-list, the console email backend (which prints whole
    emails, with personal data, to the logs), and the Gmail API backend without its three
    credentials. Contract:
    [contracts/deploy-checks.md](contracts/deploy-checks.md).
- **Rationale**: FR-004/FR-006. A failing start command fails the deploy, and Render keeps the
  last successful deploy. `deploy=True` keeps these checks out of normal `check`, tests and
  `collectstatic` (which builds with dummy values), and CI's `check --deploy` step keeps passing
  because it only fails on errors. The `RENDER` guard leaves local Compose unchanged.
- **Alternatives**: raising `ImproperlyConfigured` in `production.py` (breaks the image build's
  `collectstatic` and the CI deploy check); error-level checks (would break CI's deploy step).

## R4. Allowed hosts and health checks

- **Decision**: `production.py` appends `RENDER_EXTERNAL_HOSTNAME` to `ALLOWED_HOSTS` when set.
  `SECURE_SSL_REDIRECT` stays on.
- **Rationale**: Render sets `RENDER_EXTERNAL_HOSTNAME` (`<name>.onrender.com`) on web services
  and uses that host for health checks when there is no custom domain. Health checks count 2xx
  and 3xx as healthy, so the HTTPS redirect does not break them; a new deploy that never becomes
  healthy within 15 minutes is cancelled and the old one keeps serving. Readiness must answer
  within 5 seconds.
- **Alternatives**: hard-coding the hostname (Render may suffix the name if taken).

## R5. Email

- **Decision** (ADR-0014): a new Django email backend, `apps.notifications.backends.GmailAPIBackend`,
  sends through the **Gmail API over HTTPS** with the team Gmail account's OAuth 2.0 refresh
  token. Standard library only (`urllib`); `EMAIL_TIMEOUT` (5 s) on every call. Staging sets
  `EMAIL_BACKEND` to it plus three secrets (`GMAIL_API_CLIENT_ID`, `GMAIL_API_CLIENT_SECRET`,
  `GMAIL_API_REFRESH_TOKEN`) and the allow-list. Feature 003's flow is unchanged: the
  confirmation is sent right after registration commits. Contract:
  [contracts/gmail-api-backend.md](contracts/gmail-api-backend.md).
- **Rationale**:
  - Render's free web services block the mail ports (25, 465, 587) but not HTTPS.
  - The Gmail API is free and uses the account the team already has (validated in 003), so no
    new provider is added.
  - A backend keeps ADR-0005's adapter: services keep calling Django's mail API, and local
    Mailpit is unchanged.
  - Failures surface as `OSError` subclasses, which 003 already catches and logs as
    "confirmation failed".
- **Constraints**: with the OAuth consent screen in "Testing", Google expires the refresh token
  after 7 days. That is enough for the demo; the runbook covers renewal, and verification would
  only be needed to publish the app. Gmail's daily sending limit is far above demo volume.
- **Logs**: the default `consolemail://` must never be used on a deployment, because it writes
  whole emails with personal data to the logs (`core.W009`).
- **Alternatives**:
  - paid web plan + Gmail SMTP: no code, about $2 a week; rejected, not free;
  - cron job sending everything: not free, and confirmations would be delayed;
  - Brevo or Resend over HTTPS: free tiers and similar code, but a new account and sender
    verification;
  - no email: free, but not demonstrable on staging.

## R6. Running commands on staging (seed, train, superuser, scheduler)

- **Decision**: run one-off commands from a team member's machine against the database's
  **external connection string** (Render dashboard → database → Connections), with the
  production settings and the staging values in a local, uncommitted env file in the scratch
  area:
  - setup, in order: `createsuperuser`, `seed_demo_data`, `seed_demo_history`, `train_model`;
  - during the demo: `run_scheduled_jobs --digest-now` (the digest, once per recipient per day)
    and `run_scheduled_jobs` (retries within 24 hours).
- **Rationale**:
  - free web services have no shell and no one-off jobs, and cron jobs are not free;
  - the model is stored in the database (`ia.ModelVersion.card`), so the web service uses it at
    once;
  - the scheduler is idempotent (feature 003), so manual runs are safe;
  - the env file holds the Gmail secrets too, so the laptop sends the digest through the same
    backend.
- **Alternatives**: a temporary paid shell (not free); seeding in the start command (would
  reseed on every deploy); a GitHub Actions schedule (would put the database URL and Gmail
  secrets in GitHub).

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

## R11. Reset and tear-down

- **Decision**:
  - Reset (after the smoke test, or a bad demo): from the team machine (R6), rebuild the
    disposable `public` schema, rerun migrations and `createcachetable`, then R6's seed and
    training commands. `manage.py flush` is unsuitable: it deletes groups and catalog rows
    inserted by data migrations but leaves those migrations marked applied. The schema rebuild
    was verified locally on PostgreSQL 16 during T030. Schedule a short maintenance window and
    restart the web service afterwards (SC-003).
  - Tear-down after the training: delete the web service, database and environment group in the
    dashboard; delete the local env file. Recreating later is S1 again.
- **Rationale**: demo data only and a lifetime of a few days: the free database's 30-day limit
  and lack of backups do not matter, and reseeding is the recovery.

## R12. Cold starts

- **Decision**: accept spin-down (ADR-0011). Before the demo or training, open `/health/ready`
  and the portal about 2 minutes ahead (runbook).
- **Rationale**: free web services sleep after 15 minutes idle and take about a minute to wake;
  latency targets apply to a warm service.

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

## R15. Prediction model hosting

- **Decision**: keep the model inside the backend (no change). Predictions are computed in
  `apps/ia/predictions.py` with the standard `math` module from coefficients stored in
  `ModelVersion.card`; scikit-learn is used only by `train_model`, run from the team machine (R6).
- **Rationale**: no ML library is loaded per request. A separate host (for example Hugging Face
  Spaces) would send lead features, including the prospect's message, to a third party
  (constitution IV, Ley 29733), add a second cold start and a service-to-service secret, and
  need a new ADR.

## R16. Cost and lifetime

- **Decision**: $0. Free web service and free database only, up for the rehearsal, demo and
  training days, then deleted.
- **Rationale**: team decision. Render's free web service gets 750 instance hours a month (one
  service uses at most ~744) and the free database lasts 30 days, both beyond a few days.

