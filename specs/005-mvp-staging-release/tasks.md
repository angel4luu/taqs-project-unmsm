---
description: "Task list for 005 MVP staging release"
---

# Tasks: MVP Staging Release

**Input**: Design documents from `specs/005-mvp-staging-release/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: test-first (constitution III) for the deployment checks `core.W001`–`W010`, the demo
banner, `ALLOWED_HOSTS` from `RENDER_EXTERNAL_HOSTNAME`, and `GmailAPIBackend` (`urlopen`
mocked, no network; no token, address or email content in logs). Write each test, run it, and
see it fail before writing the code.

**Organization**: by user story. Tasks marked **(manual)** are done by the team on Render,
Google Cloud or with the frontend team; an implementing agent does not push, deploy or touch
Render, and records only that the task is pending.

**Running tests locally**: `docker compose exec web uv run pytest <path>` (Compose PostgreSQL),
or against the local container `DATABASE_URL=postgres://postgres:pg@localhost:55432/crm`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: US1–US6 from [spec.md](spec.md)

---

## Phase 1: Setup

**Purpose**: settings and CI groundwork shared by every story.

- [X] T001 Add `push: branches: [main]` next to `pull_request:` under `on:` in `.github/workflows/ci.yml`, so Render's `autoDeployTrigger: checksPass` has checks to wait for on `main` commits (research R2); change nothing else in the workflow
- [X] T002 In `config/settings/base.py`: add `DEMO_ENVIRONMENT = env.bool("DEMO_ENVIRONMENT", default=False)`; set `TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]`; after the `EMAIL_URL` line add `EMAIL_BACKEND = env("EMAIL_BACKEND", default=EMAIL_BACKEND)  # noqa: F821` (an explicit backend wins over `EMAIL_URL`) and `GMAIL_API_CLIENT_ID`, `GMAIL_API_CLIENT_SECRET`, `GMAIL_API_REFRESH_TOKEN` read with `env(..., default="")` ([gmail-api-backend.md](contracts/gmail-api-backend.md) §Location)
- [X] T003 [P] Add `DEMO_ENVIRONMENT=true` (with a one-line comment: shows the admin demo banner) to `.env.example`; add commented, empty `EMAIL_BACKEND=`, `GMAIL_API_CLIENT_ID=`, `GMAIL_API_CLIENT_SECRET=`, `GMAIL_API_REFRESH_TOKEN=` lines with a note that local development keeps Mailpit
- [X] T004 [P] Create the empty project template directory `templates/admin/` (the banner template comes in US3)

**Checkpoint**: `uv run pytest -q` still passes; `manage.py check` is silent.

---

## Phase 2: Foundational (blocking, test-first)

**Purpose**: the start-up refusal of unsafe settings, the Gmail transport and the Render host
name. US1 cannot deploy safely without them.

### Tests first

- [X] T005 [P] Write `apps/core/tests/test_deploy_checks.py` per [deploy-checks.md](contracts/deploy-checks.md) §Tests: one good-settings baseline (via `override_settings`: real Turnstile secret, default verifier, HTTPS CORS origin, explicit `ALLOWED_HOSTS`, HTTPS `PORTAL_BASE_URL`, Gemini off, locmem backend) that yields no `core.*` warnings; then, for each of `core.W001`–`W010`, one test that changes only the triggering setting and asserts that ID is returned (call the check functions or `django.core.checks.run_checks(include_deployment_checks=True)` filtered to `id.startswith("core.")`) and one that the good value is silent. Include: W002 for each `1x0000…`, `2x0000…`, `3x0000…`; W004 for an `http://` origin and for both lists empty; W005 for `[]` and `["*"]`; W008 only when `DEMO_ENVIRONMENT=True`, a non-console/locmem/dummy backend and empty allow-list; W009 for `django.core.mail.backends.console.EmailBackend`; W010 for `apps.notifications.backends.GmailAPIBackend` with each credential empty in turn. Assert every message contains no setting value (for example the secret string never appears) and that `run_checks(include_deployment_checks=False)` returns no `core.W0xx`
- [X] T006 [P] Write `apps/notifications/tests/test_gmail_backend.py` per [gmail-api-backend.md](contracts/gmail-api-backend.md) §Tests, patching `apps.notifications.backends.urlopen` (no network) with fake responses (context managers with `.status` and `.read()`): (a) one message → one token call to `https://oauth2.googleapis.com/token` whose form body has `grant_type=refresh_token`, the client ID, secret and refresh token, and one send call to `https://gmail.googleapis.com/gmail/v1/users/me/messages/send` with `Authorization: Bearer <token>` and a JSON `raw` that base64url-decodes to a MIME message with the right `To`, `From`, `Subject`, a `text/plain` and a `text/html` part (use `EmailMultiAlternatives`); returns 1; (b) two messages → one token call, two sends, returns 2; (c) a second `send_messages` on a new instance reuses the cached token; with time patched past `expires_in − 60` it refreshes; (d) `HTTPError` 401 on send → one refresh and one retry, returns 1; (e) `HTTPError` 500 and `TimeoutError` on send raise an `OSError` subclass; with `fail_silently=True` return 0 and raise nothing; (f) any credential empty → `ImproperlyConfigured`; (g) every request is made with `timeout=settings.EMAIL_TIMEOUT`; (h) with `caplog` at DEBUG over all of the above, no log record contains the token, refresh token, client secret, recipient address or body text. Clear the module-level token cache in a fixture
- [X] T007 [P] Write a feature-003 integration test in `apps/notifications/tests/test_gmail_backend.py`: with `EMAIL_BACKEND="apps.notifications.backends.GmailAPIBackend"`, credentials set, the recipient in `EMAIL_ALLOWED_RECIPIENTS` and `urlopen` mocked, a web registration through the existing intake service sets `confirmation_sent_at`; with the send mocked to fail, `confirmation_sent_at` stays empty and the log has `confirmation failed` with no address or token (reuse 003's registration factories/helpers in `apps/notifications/tests/`)
- [X] T008 [P] Write `apps/core/tests/test_production_settings.py`: import `config.settings.production` in a subprocess (or reload the module with `monkeypatch.setenv`) with `DJANGO_SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS=api.example.org` and `RENDER_EXTERNAL_HOSTNAME=crm-backend-stg.onrender.com` set, and assert `ALLOWED_HOSTS == ["api.example.org", "crm-backend-stg.onrender.com"]`; without `RENDER_EXTERNAL_HOSTNAME` it is unchanged; also assert `SECURE_REDIRECT_EXEMPT` matches `health/live` and `health/ready` (so Render's plain-HTTP health check reaches the readiness view instead of a 301)

### Implementation

- [X] T009 Create `apps/core/checks.py` with the ten checks of [deploy-checks.md](contracts/deploy-checks.md) §Deployment checks, each `@register(Tags.security, deploy=True)`, returning `checks.Warning(msg, id="core.W00x")` with the exact English messages from the table; W008's "not a real backend" set is the console, locmem and dummy backends; messages name settings, never values. Import it in `CoreConfig.ready()` in `apps/core/apps.py`. Run T005 until green
- [X] T010 Create `apps/notifications/backends.py` with `GmailAPIBackend(BaseEmailBackend)` per [gmail-api-backend.md](contracts/gmail-api-backend.md) §Behaviour, standard library only (`urllib.request.urlopen` imported at module level as `urlopen`, `urllib.parse`, `json`, `base64`, `time`, `threading.Lock`): module-level cache `{client_id: (token, expires_at)}`; token refresh 60 s before expiry; `raw = base64.urlsafe_b64encode(message.message().as_bytes())`; retry once on 401; every call with `timeout=settings.EMAIL_TIMEOUT`; non-2xx raise (`HTTPError` is an `OSError`); `fail_silently` swallows `OSError` and does not count the message; missing credential → `ImproperlyConfigured` naming the setting only; no logging. About 60 lines. Run T006 and T007 until green
- [X] T011 In `config/settings/production.py`: after the security settings, `if hostname := env("RENDER_EXTERNAL_HOSTNAME", default=""): ALLOWED_HOSTS = [*ALLOWED_HOSTS, hostname]` (import `env` and `ALLOWED_HOSTS` from `.base` explicitly, like `STORAGES`), and `SECURE_REDIRECT_EXEMPT = [r"^health/"]`. Run T008 until green
- [X] T012 Update `bin/start-web.sh` per [deploy-checks.md](contracts/deploy-checks.md) §Start command: before `migrate`, `if [ "${RENDER:-}" = "true" ]; then python manage.py check --deploy --fail-level WARNING; fi` (with `set -e` this stops the start); keep the comment explaining why. Verify locally with quickstart L's `docker compose run … sh bin/start-web.sh` that it prints `core.W001` and `core.W009` and exits non-zero, and that without `RENDER` the local stack starts as before
- [X] T013 Run the full suite and the CI gates (`ruff check`, `ruff format --check`, `pytest --cov=apps`, coverage ≥ 80, `makemigrations --check`, `spectacular --validate --fail-on-warn`, `check --deploy` with production settings, which must still exit 0 because the new checks are warnings)

**Checkpoint**: start-up refuses unsafe settings on Render; the Gmail backend is tested; CI green.

---

## Phase 3: User Story 1 — Deploy from `main` (P1) 🎯 MVP

**Goal**: staging is declared in `render.yaml`, created once from it, and redeploys itself after
CI passes on `main`.

**Independent test**: quickstart S1.

- [X] T014 [US1] Create `render.yaml` per [render-blueprint.md](contracts/render-blueprint.md): web service `crm-backend-stg` (`type: web`, `runtime: docker`, `plan: free`, `region: virginia`, `dockerfilePath: ./Dockerfile`, `healthCheckPath: /health/ready`, `autoDeployTrigger: checksPass`, `envVars`: `fromGroup: crm-stg-shared` and `DATABASE_URL` `fromDatabase: {name: crm-stg, property: connectionString}`); database `crm-stg` (`plan: free`, `postgresMajorVersion: "16"`, `region: virginia`); environment group `crm-stg-shared` with every variable in the contract's table, literal values where the table gives one and `sync: false` for every "dashboard" row. No cron job, no secret values. Header comment pointing to the runbook and ADR-0014
- [X] T015 [US1] Validate the blueprint: `render blueprints validate render.yaml` if the Render CLI is installed; otherwise parse it with `python -c "import yaml…"` and check by hand against the contract, and note in the runbook that the CLI validation is done during T018
- [X] T016 [US1] Create `docs/operations/staging-runbook.md` with these sections (English, technical): Overview (what staging is, demo data only, $0, lifetime, ADR-0014); Google Cloud setup and token renewal (from [gmail-api-backend.md](contracts/gmail-api-backend.md) §One-off setup, including the 7-day expiry, where the refresh token appears in the Playground, and revoking access); Create the environment (Blueprint from `main`; fallback for a rejected free database, R1); Secrets (each `sync: false` variable, where its value comes from, how to rotate, and that rotating `DJANGO_SECRET_KEY` signs everyone out); Commands from a team machine (uncommitted env file in a scratch area, the database's **external** URL as `DATABASE_URL`, `DJANGO_SETTINGS_MODULE=config.settings.production`, then `createsuperuser`, `seed_demo_data`, `seed_demo_history`, `train_model`, `run_scheduled_jobs [--digest-now]`); Deploy and rollback; Warming before the demo (R12); Reading logs; Reset demo data; Real data is forbidden (only anonymized samples); Tear-down; Adding a scheduled job later (FR-017); Troubleshooting (start-up refused with `core.W0xx`, health check failing, CORS errors, `invalid_grant` from Google = expired token). Leave a "Rehearsal log" heading for T018
- [X] T017 [US1] (manual) Google Cloud setup per runbook — **done 2026-12-07**: OAuth client and refresh token created, Gmail API enabled, and a one-off test send through the API returned HTTP 200. Record the date the refresh token was issued in the runbook's rehearsal log (expires 7 days later)
- [ ] T018 [US1] (manual) Deploy rehearsal, quickstart S1 steps 1–3: create the Blueprint, enter the secrets, wait for "Live", `curl $API/health/ready` → 200, seed from a team machine. Record date, URL, timings and problems in the runbook's rehearsal log
- [ ] T019 [US1] (manual) Quickstart S1 steps 4–5: a trivial merged PR deploys after CI on `main` within 15 minutes; a failing CI run deploys nothing. Record in the rehearsal log (SC-001 needs 3 consecutive merges; count them through the feature)

**Checkpoint**: staging is live with demo data and redeploys from `main`.

---

## Phase 4: User Story 3 — Safe and marked as a demo (P1)

**Goal**: the admin banner, and a recorded security checklist run.

**Independent test**: banner tests; quickstart S3.

- [X] T020 [P] [US3] Write `apps/core/tests/test_demo_banner.py` (test-first): with `DEMO_ENVIRONMENT=True`, `GET /gestion/login/` and, signed in as a superuser, `GET /gestion/` both contain "Entorno de demostración" and "los datos son ficticios"; with `DEMO_ENVIRONMENT=False` neither page contains "Entorno de demostración"
- [X] T021 [US3] Create `apps/core/context_processors.py` with `environment(request) -> {"demo_environment": settings.DEMO_ENVIRONMENT}` and add `"apps.core.context_processors.environment"` to `TEMPLATES[0]["OPTIONS"]["context_processors"]` in `config/settings/base.py`
- [X] T022 [US3] Create `templates/admin/base_site.html`: `{% extends "admin/base.html" %}`, reproduce Django's `base_site.html` blocks (`title`, `branding`, `nav-global`) so the admin looks unchanged, and override `{% block messages %}` (or `header`'s neighbour that renders on the login page too) to show, when `demo_environment`, a full-width banner: **Entorno de demostración**: los datos son ficticios. No registre datos personales reales. Inline style only (no new static file), readable in light and dark admin themes; no markup at all when false. Run T020 until green
- [X] T023 [P] [US3] Create `docs/operations/security-checklist.md` with checks C1–C17 from [security-checklist.md](contracts/security-checklist.md) (how and pass criteria), a section for accepted exceptions, and an empty results table template (date, commit, run by, each item's result and evidence)
- [ ] T024 [US3] (manual) Run C1–C17 against staging (quickstart S3) and fill the results table; run C10 together with quickstart S5 and set `NUM_PROXIES=2` if the second network shares a bucket

**Checkpoint**: banner on every admin page; checklist results committed.

---

## Phase 5: User Story 2 — Full flow with the deployed frontend (P1)

**Goal**: the demo's "done when": public form → portal Kanban → IA y Analítica on staging.

**Independent test**: quickstart S2.

- [ ] T025 [US2] (manual, with the frontend team) Give them the API URL and confirm their Vercel production deploy uses `NEXT_PUBLIC_API_URL=$API`, the Turnstile widget is registered for the production and preview hostnames, and they hand over the secret key; set `TURNSTILE_SECRET_KEY` and, once the Vercel scope slug is known, `CORS_ALLOWED_ORIGIN_REGEXES` in the dashboard. Note the frontend follow-ups from 003's validation (digest links opening a new tab and landing on `/portal/` after sign-in) as non-blocking
- [ ] T026 [US2] (manual) Run quickstart S2 steps 1–5 in a browser and record each result in the quickstart's validation log (SC-002)

**Checkpoint**: full flow works on staging with zero console errors.

---

## Phase 6: User Story 4 — Email on staging at no cost (P2)

**Goal**: confirmations arrive within a minute through the Gmail API; digest by hand.

**Independent test**: quickstart S2.1 and S4.

- [X] T027 [US4] Local end-to-end with the real Gmail API before staging: with `EMAIL_BACKEND=apps.notifications.backends.GmailAPIBackend`, the three `GMAIL_API_*` values read from the private env file outside the repo (never printed, never committed), `EMAIL_ALLOWED_RECIPIENTS` = the team's test inbox, register one prospect with that address through the local API (staff quick-add or the public endpoint with the Turnstile test keys) and confirm `confirmation_sent_at` is set and the email arrives within a minute; then register one non-allow-listed address and confirm `email captured` in the logs and nothing sent. Record the result (no addresses) in the quickstart's validation log
- [ ] T028 [US4] (manual) On staging: quickstart S2.1 (confirmation within 1 minute, SC-009) and S4 steps 1–3 (allow-list capture, manual `run_scheduled_jobs --digest-now` from a team machine then a second run that sends nothing, logs free of addresses and names). Record in the validation log

**Checkpoint**: SC-007 and SC-009 verified.

---

## Phase 7: User Story 6 — Registration load smoke test (P3)

**Goal**: a repeatable, standard-library smoke test and its staging result.

**Independent test**: quickstart S6.

- [X] T029 [P] [US6] Create `tools/smoke_registration.py` per [smoke-test.md](contracts/smoke-test.md): `argparse` flags `--base-url`, `--email`, `--count 60`, `--duration 300`, `--workers 4`, `--warm`; password only from `SMOKE_PASSWORD`; `urllib` + `concurrent.futures.ThreadPoolExecutor`; token from `POST /api/v1/auth/token/` with `{"username", "password"}`; staff quick-add `POST /api/v1/registrations/` bodies with `channel: "whatsapp"`, unique phone, `smoke.NNN@example.com`, `first_name: "Smoke"`, `last_name: "Test NNN"` (check feature 001's registration serializer for the other required fields: program, consent); print the three summary lines from the contract; exit 0 on PASS, 1 on FAIL; never print the token. Keep it out of pytest collection (`tools/` is outside `apps/`)
- [X] T030 [US6] Run the smoke test locally against Compose with a short run (`--count 10 --duration 20`) to check it works end to end; then reset local demo data
- [ ] T031 [US6] (manual) Run it on warm staging (quickstart S6), record the output in the quickstart's validation log (SC-005), then reset staging's demo data per the runbook

**Checkpoint**: smoke test result recorded.

---

## Phase 8: User Story 5 — Runbook, manuals and training (P2)

**Goal**: anyone on the team can operate staging; staff can use the portal.

**Independent test**: quickstart S7.

- [X] T032 [P] [US5] Create `docs/manuals/manual-personal-upg.md` (es-PE, for UPG staff): sign in, the Kanban board and its stages, find unattended prospects, record a contact and a note, move a prospect, mark it as lost with a reason, set a follow-up, register a WhatsApp prospect (quick-add), the daily digest email; screen names as the frontend shows them (ask the frontend team to review)
- [X] T033 [P] [US5] Create `docs/manuals/guia-director.md` (es-PE, for the Director): sign in, "IA y Analítica" (indicators, history by cycle, predictions and what they mean), the digest, and catalog management in `/gestion/` (programs, admission cycles)
- [X] T034 [P] [US5] Create `docs/manuals/registro-capacitacion.md` (es-PE): a template with date, place/medium, facilitators, attendees (role only, or names if they agree), topics covered, tasks each attendee completed unaided (SC-008), questions, change requests, follow-ups
- [ ] T035 [US5] (manual) Runbook drill: a team member who did not do T018 resets demo data and rotates `DEMO_USER_PASSWORD` from the runbook alone, in under 1 hour (SC-003); fix any gaps they found in `docs/operations/staging-runbook.md`
- [ ] T036 [US5] (manual) Training session on staging with UPG staff and the Director; fill `docs/manuals/registro-capacitacion.md`

**Checkpoint**: runbook drilled; training recorded.

---

## Phase 9: Tear-down (after training)

- [ ] T037 (manual) Follow the runbook's tear-down (quickstart S8): delete the web service, database and environment group; delete the local env file with staging values; revoke the Google OAuth grant and delete the client secret; tell the frontend team the API is gone; confirm Render billing shows $0 (SC-006)

---

## Phase 9b: Demo bot-check bypass (added 2026-12-07)

- [X] T043 [US2] Test-first `TURNSTILE_DEMO_BYPASS` (default off; effective only with `DEMO_ENVIRONMENT=true`): `apps.intake.turnstile.demo_bypass`/`get_verifier()`, `core.I001` notice replacing W001–W003, `core.W011` outside demo; tests in `apps/intake/tests/test_turnstile.py`, `apps/intake/tests/test_api_registration.py`, `apps/core/tests/test_deploy_checks.py`; flag in `render.yaml`; FR-008 exception, C11 accepted exception, ADR-0014, runbook and contracts updated

---

## Phase 10: Polish & cross-cutting

- [X] T038 [P] Update `docs/architecture/overview.md` deployment section (free web + free Postgres, no cron on staging, Gmail API backend, commands from a team machine) and answer OQ-1/OQ-2 as decided
- [X] T039 [P] Update `docs/architecture/roadmap.md`: 003 merged; 005 status and the staging differences (no cron job, Gmail API)
- [X] T040 [P] Update `CLAUDE.md`: staging notes under Stack (free plan, no cron job on staging, Gmail API backend via `EMAIL_BACKEND`) and Commands (pointer to the runbook's "Commands from a team machine")
- [ ] T041 Set ADR-0014's status to Accepted in `docs/adr/0014-free-demo-staging.md` and `docs/adr/README.md` once the team accepts it (manual decision; leave Proposed until then)
- [X] T042 Run every quality gate from `CLAUDE.md` §Commands and confirm green; mark finished tasks `[X]`

---

## Dependencies & execution order

- **Setup (T001–T004)** → **Foundational (T005–T013)** → user stories.
- **US1 (T014–T019)** needs Foundational; its manual steps (T018, T019) need the code on `main`
  (the PR merged with the team's approval).
- **US3**: T020–T023 (code and doc) can start right after Foundational, in parallel with US1;
  T024 needs staging live (T018).
- **US2** needs T018 and the frontend team (T025).
- **US4**: T027 needs only T010 (local); T028 needs T018.
- **US6**: T029–T030 need only the local stack; T031 needs T018.
- **US5**: T032–T034 anytime; T035–T036 need staging with demo data.
- **Tear-down (T037)** after T036. **Polish** T038–T040 anytime after the design is stable;
  T041 is a team decision; T042 last.

## Parallel examples

```text
# Foundational tests, all at once (different files):
T005 apps/core/tests/test_deploy_checks.py
T006 + T007 apps/notifications/tests/test_gmail_backend.py
T008 apps/core/tests/test_production_settings.py

# After Foundational, code that needs no Render:
T014 render.yaml · T020–T022 banner · T023 checklist doc · T029 smoke script · T032–T034 manuals
```

## Implementation strategy

1. **MVP (code)**: Phases 1–2, then T014–T016, T020–T023, T027, T029–T030 and the docs. All of
   this is local and testable without Render. Open the PR (with the team's approval).
2. **After merge**: the team runs the manual tasks in order: T018–T019 (rehearsal), T025–T026
   (full flow), T024 (security checklist), T028 (email), T031 (smoke), T035–T036 (drill and
   training), T037 (tear-down).
3. Record every manual result in the runbook's rehearsal log, the security checklist, or the
   quickstart's validation log.
