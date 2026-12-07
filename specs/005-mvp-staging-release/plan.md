# Implementation Plan: MVP Staging Release

**Branch**: `005-mvp-staging-release` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-mvp-staging-release/spec.md`

## Summary

Deploy the merged backend (001, 002, 003, 006) to one **free** Render staging environment
holding demo data only, reachable by the deployed frontend, for the few days of the demo and the
training, then delete it. Team decisions (2026-12-07): $0, confirmations must arrive at once,
new code is fine. Render's free plan has no cron jobs and blocks the mail ports from web
services, so staging sends email through the team Gmail account's **HTTPS API** with a new,
standard-library email backend, and the daily digest is sent by running the scheduler by hand
(ADR-0014, proposed in this PR).

Code changes are small:

- a `render.yaml` blueprint: free Docker web service and free PostgreSQL 16 in `virginia`, one
  environment group with `sync: false` secrets, the Gmail API backend selected through
  `EMAIL_BACKEND`, deploy after checks pass;
- `apps/notifications/backends.py`: `GmailAPIBackend` (OAuth refresh token → access token →
  `users.messages.send`; `urllib` only; 5 s timeouts; failures as `OSError`, which feature 003
  already handles);
- CI on pushes to `main`, so Render has checks to wait for;
- start-up refusal of unsafe settings through new `--deploy` warnings, run by
  `bin/start-web.sh` when `RENDER=true`, including a check that refuses the console email
  backend (it would print whole emails, with personal data, to the logs) and the Gmail backend
  without its credentials;
- `RENDER_EXTERNAL_HOSTNAME` in `ALLOWED_HOSTS`;
- an "Entorno de demostración" admin banner behind `DEMO_ENVIRONMENT`;
- a standard-library smoke test script.

The rest is operations and documentation:
- the deploy rehearsal;
- the one-off Google Cloud setup for the Gmail API (free);
- seeding, and the manual digest run, from a team machine through the database's external
  connection string;
- CORS and Turnstile configuration with the frontend team;
- the security checklist and the end-to-end run;
- the runbook, the Spanish manuals and the training record;
- tear-down after the training.

## Technical Context

**Language/Version**: Python 3.12, Django 5.2 LTS, DRF (unchanged)

**Primary Dependencies**: no new dependencies. Render Blueprint (`render.yaml`), Render CLI
(local validation only), Gmail API over HTTPS (team account, OAuth 2.0; called with `urllib`)

**Storage**: Render Postgres 16, free plan (1 GB, no backups; its 30-day limit exceeds the few
days staging lives); no schema change

**Testing**: pytest + pytest-django on PostgreSQL for the checks, banner, settings and the Gmail
backend (HTTP mocked); manual
validation on staging per [quickstart.md](quickstart.md)

**Target Platform**: Render, region `virginia`: Docker web service (free), Postgres (free);
frontend on Vercel

**Project Type**: web service (backend API + Django admin)

**Performance Goals**: warm service: 60 registrations in 5 minutes with 0 server errors and
p95 < 1 s (SC-005); deploy live within 15 minutes of checks passing (SC-001)

**Constraints**:
- $0 and demo data only; up for a few days, then deleted.
- Free web service: spins down after 15 minutes, no shell, no pre-deploy command, mail ports
  blocked (HTTPS open); no cron job.
- Gmail refresh token in test mode expires after 7 days.
- Render health checks must answer in under 5 s.
- Secrets never in the repo; no email content in logs.
- Gemini disabled.
- No new dependency.

**Scale/Scope**: about 10 users (team, UPG staff, Director); about 60 demo leads plus 3
synthetic cycles; about 1,000 prospects per cycle as the design load

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. API-first | No API change; OpenAPI unchanged. The only HTML is the admin banner, inside the Django admin | ✅ |
| II. Traceability | No domain change. The smoke test writes through the normal service; staging is then reset, since history is append-only | ✅ |
| III. Test-first | Deploy checks (`core.W001`–`W010`), banner, `ALLOWED_HOSTS` and the Gmail backend are tested first ([deploy-checks.md](contracts/deploy-checks.md), [gmail-api-backend.md](contracts/gmail-api-backend.md) §Tests). No domain rules change; 003's once-only and allow-list tests still pass. Coverage gate unchanged | ✅ |
| IV. Personal data & least privilege | Demo data only; secrets `sync: false`; HTTPS, HSTS, strict CORS (production origin + scoped previews); real Turnstile; 8 h token; email only to the allow-list and no email content or tokens in logs (`core.W009`, backend tests); Gemini off; logs checked for personal data (C13, C14). Email content goes to Google's API, as it would through Gmail SMTP: demo and team addresses only | ✅ |
| V. MVP simplicity | One blueprint with two free resources; no new libraries (the backend and the smoke test use the standard library); the backend is an adapter behind Django's mail API (constitution V: integrations behind an adapter) | ✅ |
| Stack: deployment (ADR-0011) | Free Docker web service, free Postgres 16, `virginia`, migrations at container start, deploy after checks pass. ADR-0011's cron job is left out on staging: a deviation, proposed as ADR-0014 in this PR (Governance) | ✅ (with ADR-0014) |
| Stack: background work and email (ADR-0005) | Email stays behind Django's backend interface (new transport, same adapter); `run_scheduled_jobs` unchanged and run by hand on staging (ADR-0014) | ✅ |
| ADR-0006 | `NUM_PROXIES` verified on staging (S5) | ✅ |
| ADR-0010 | 8-hour token, no refresh, verified (C8) | ✅ |
| Workflow: environments | The single Render staging environment, demo data only; the runbook forbids real data | ✅ |
| Quality gates | Unchanged; CI also runs on `main` pushes | ✅ |

**Post-design re-check (after Phase 1)**: still passes. Four design choices were checked against
the principles:

- **No cron job on staging, and Gmail API email.** Both deviate from ADR-0011, so ADR-0014 is
  proposed in this PR. The scheduler is run by hand, as 003's own done-when describes, and the
  runbook says how to add a cron job back.
- **Email through a new backend.** Services are untouched. Failures follow 003's existing
  handling, and local development keeps Mailpit.
- **Deploy checks are warnings.** CI keeps passing, and the checks are fatal only in Render's
  start command.
- **The smoke test uses staff quick-add** instead of weakening Turnstile.

No unjustified violations.

## Project Structure

### Documentation (this feature)

```text
specs/005-mvp-staging-release/
├── plan.md              # This file
├── research.md          # Phase 0: R1–R16
├── data-model.md        # Phase 1: no schema change; config entities, demo data, documents
├── quickstart.md        # Phase 1: L, S1–S8 and validation log
├── contracts/
│   ├── render-blueprint.md
│   ├── gmail-api-backend.md
│   ├── deploy-checks.md
│   ├── smoke-test.md
│   └── security-checklist.md
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
render.yaml                                  # NEW: free staging blueprint
.github/workflows/ci.yml                     # + push to main
bin/start-web.sh                             # + check --deploy --fail-level WARNING when RENDER=true
config/settings/base.py                      # + DEMO_ENVIRONMENT, EMAIL_BACKEND override, GMAIL_API_*, TEMPLATES DIRS, context processor
config/settings/production.py                # + RENDER_EXTERNAL_HOSTNAME → ALLOWED_HOSTS
.env.example                                 # + DEMO_ENVIRONMENT=true
templates/admin/base_site.html               # NEW: demo banner
apps/core/checks.py                          # NEW: core.W001–W010 (deploy=True)
apps/notifications/backends.py               # NEW: GmailAPIBackend (stdlib)
apps/notifications/tests/test_gmail_backend.py  # NEW
apps/core/apps.py                            # import checks in ready()
apps/core/context_processors.py              # NEW: demo_environment
apps/core/tests/test_deploy_checks.py        # NEW
apps/core/tests/test_demo_banner.py          # NEW
apps/core/tests/test_production_settings.py  # NEW (or extend existing settings tests)
tools/smoke_registration.py                  # NEW: stdlib load smoke test
docs/adr/0014-free-demo-staging.md           # NEW (Proposed)
docs/operations/staging-runbook.md           # NEW
docs/operations/security-checklist.md        # NEW
docs/manuals/manual-personal-upg.md          # NEW (es-PE)
docs/manuals/guia-director.md                # NEW (es-PE)
docs/manuals/registro-capacitacion.md        # NEW (es-PE)
docs/architecture/overview.md                # deployment section, OQ-1/OQ-2 answers
docs/architecture/roadmap.md                 # 003 and 005 status (no cron on staging)
CLAUDE.md                                    # staging notes (runbook pointer, commands via external DB URL)
```

**Structure Decision**: same modular monolith. The checks and the context processor belong to
`apps.core` (cross-cutting). The banner template is in a project `templates/` directory because
`django.contrib.admin` precedes `apps.core` in `INSTALLED_APPS`. The smoke test is a standalone
client script in `tools/`, outside `apps/`.

## Phase outline (for /speckit-tasks)

1. **Setup**:
   - CI on `main` pushes.
   - `DEMO_ENVIRONMENT` in settings and `.env.example`.
   - Project template directory.
2. **Foundational (test-first)**:
   - Tests for `core.W001`–`W010`, then the checks.
   - Gmail backend tests (HTTP mocked), then `GmailAPIBackend` and its settings.
   - The `ALLOWED_HOSTS` test, then `production.py`.
   - `start-web.sh` refusal on Render.
3. **US1 deploy**:
   - `render.yaml` and its validation.
   - Runbook sections: Google Cloud setup and token renewal, create, secrets, commands via the
     external DB URL (seed, train, digest), deploy and rollback, reset, tear-down, adding a cron
     job later.
   - Deploy rehearsal (S1). Its log goes in the runbook.
4. **US3 safety**:
   - Banner tests, then the banner.
   - Security checklist document and its run (S3).
5. **US2 full flow**:
   - CORS and Turnstile configuration with the frontend team.
   - Seeding from a team machine.
   - End-to-end run (S2), recorded.
6. **US4 email**:
   - Confirmation within a minute (S2.1).
   - Allow-list capture, manual digest run, once per day, and no email content in logs (S4).
7. **US6 smoke test**:
   - `tools/smoke_registration.py`, checked locally against Compose.
   - Staging run (S6) and reset.
8. **US5 docs and training**:
   - Runbook completed.
   - Spanish manuals with the frontend team.
   - Runbook drill (S7).
   - Training session and record.
9. **Tear-down** after training (S8).
10. **Polish**:
    - ADR-0014 status; architecture docs, roadmap, `CLAUDE.md`.
    - Quickstart validation log.
    - Quality gates.

## Risks

| Risk | Mitigation |
|---|---|
| `plan: free` rejected for the database in the blueprint | R1 fallback: create the free database in the dashboard with the same name |
| Cold start during the demo | Warm the service 2 minutes ahead (runbook, R12) |
| Gmail refresh token expires (7 days in test mode) or is revoked | Sends fail without affecting registration; renew in the OAuth Playground (runbook, 5 minutes) and run the scheduler by hand to send pending confirmations |
| Google flags the unverified app or blocks the send scope | Test-mode apps may send for their test users; if blocked, fall back to the paid web plan + Gmail SMTP (about $2 a week, configuration only) |
| Render suspends the free service for outbound API traffic | Demo traffic is a handful of calls |
| The local env file with staging secrets leaks | Kept in the scratch area, never in the repo; deleted at tear-down; secrets rotated if exposed |
| Frontend not deployed, or Turnstile widget missing, by demo day | S2 can run against a local frontend build pointing at staging; registration on staging still needs the real widget, so this is the critical frontend dependency |
| `NUM_PROXIES` wrong (shared throttle bucket) | S5 detects it; change the env var, no code change |

## Complexity Tracking

| Violation | Why needed | Simpler alternative rejected because |
|---|---|---|
| ADR-0011's cron job left out on staging (ADR-0014) | Cron jobs have no free plan | Keeping it costs money; manual runs cover a few days |
| New email transport (Gmail API backend) instead of SMTP (ADR-0014) | Free web services block the mail ports; confirmations must be instant and free | SMTP from a paid plan costs money; a cron-only sender is not free and delays confirmations |
