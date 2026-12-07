# Implementation Plan: MVP Staging Release

**Branch**: `005-mvp-staging-release` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/005-mvp-staging-release/spec.md`

## Summary

Deploy the merged backend (001, 002, 003, 006) to one Render staging environment holding demo
data only, reachable by the deployed frontend, and train UPG staff on it. The code changes are
small:

- a `render.yaml` blueprint (free Docker web service, free PostgreSQL 16, one cron job running
  `run_scheduled_jobs` every 15 minutes, one environment group with `sync: false` secrets,
  `virginia`, deploy after checks pass);
- CI on pushes to `main`, so Render has checks to wait for;
- start-up refusal of unsafe settings through new `--deploy` warnings run by `bin/start-web.sh`
  on Render;
- `RENDER_EXTERNAL_HOSTNAME` in `ALLOWED_HOSTS`;
- an "Entorno de demostración" admin banner behind `DEMO_ENVIRONMENT`;
- a standard-library smoke test script.

The rest is operations and documentation: the deploy rehearsal, seeding from the cron job's
shell, Brevo SMTP on port 2525 (Render's free plan blocks 25/465/587), CORS and Turnstile
configuration with the frontend team, the security checklist, the end-to-end run, the runbook,
the Spanish manuals and the training record.

## Technical Context

**Language/Version**: Python 3.12, Django 5.2 LTS, DRF (unchanged)

**Primary Dependencies**: no new dependencies. Render Blueprint (`render.yaml`), Render CLI
(local validation only), Brevo free SMTP relay (configuration only)

**Storage**: Render Postgres 16, free plan (30-day expiry, 1 GB, no backups); no schema change

**Testing**: pytest + pytest-django on PostgreSQL for the checks, banner and settings; manual
validation on staging per [quickstart.md](quickstart.md)

**Target Platform**: Render, region `virginia`: Docker web service (free), cron job
(`0.5c-512mb`), Postgres (free); frontend on Vercel

**Project Type**: web service (backend API + Django admin)

**Performance Goals**: warm service: 60 registrations in 5 minutes with 0 server errors and
p95 < 1 s (SC-005); deploy live within 15 minutes of checks passing (SC-001)

**Constraints**:
- Demo data only.
- Free web service: spins down after 15 minutes, no shell, outbound SMTP 25/465/587 blocked.
- Render health checks must answer in under 5 s.
- Secrets never in the repo.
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
| III. Test-first | Deploy checks, banner and `ALLOWED_HOSTS` behaviour are tested first ([deploy-checks.md](contracts/deploy-checks.md) §Tests). No domain rules change. Coverage gate unchanged | ✅ |
| IV. Personal data & least privilege | Demo data only; secrets `sync: false`; HTTPS, HSTS, strict CORS (production origin + scoped previews); real Turnstile; 8 h token; email only to the allow-list; Gemini off; logs checked for personal data (C13) | ✅ |
| V. MVP simplicity | One blueprint, no new services or libraries; the smoke test uses the standard library; email via SMTP configuration, not a new SDK | ✅ |
| Stack: deployment (ADR-0011) | Render web (Docker, free), Postgres 16 (free), one cron job, `virginia`, migrations at container start, deploy after checks pass | ✅ |
| Stack: background work (ADR-0005) | Cron job runs `run_scheduled_jobs`; no Celery or Redis | ✅ |
| ADR-0006 | `NUM_PROXIES` verified on staging (S5) | ✅ |
| ADR-0010 | 8-hour token, no refresh, verified (C8) | ✅ |
| Workflow: environments | The single Render staging environment, demo data only; the runbook forbids real data | ✅ |
| Quality gates | Unchanged; CI also runs on `main` pushes | ✅ |

**Post-design re-check (after Phase 1)**: still passes. Three design choices were checked
against the principles:
- Email through port 2525 needs no code change.
- The deploy checks are warnings, so CI keeps passing, and they are fatal only in Render's
  start command.
- The smoke test uses staff quick-add instead of weakening Turnstile.

No violations.

## Project Structure

### Documentation (this feature)

```text
specs/005-mvp-staging-release/
├── plan.md              # This file
├── research.md          # Phase 0: R1–R14
├── data-model.md        # Phase 1: no schema change; config entities, demo data, documents
├── quickstart.md        # Phase 1: L, S1–S7 and validation log
├── contracts/
│   ├── render-blueprint.md
│   ├── deploy-checks.md
│   ├── smoke-test.md
│   └── security-checklist.md
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
render.yaml                                  # NEW: staging blueprint
.github/workflows/ci.yml                     # + push to main
bin/start-web.sh                             # + check --deploy --fail-level WARNING when RENDER=true
config/settings/base.py                      # + DEMO_ENVIRONMENT, TEMPLATES DIRS, context processor
config/settings/production.py                # + RENDER_EXTERNAL_HOSTNAME → ALLOWED_HOSTS
.env.example                                 # + DEMO_ENVIRONMENT=true
templates/admin/base_site.html               # NEW: demo banner
apps/core/checks.py                          # NEW: core.W001–W008 (deploy=True)
apps/core/apps.py                            # import checks in ready()
apps/core/context_processors.py              # NEW: demo_environment
apps/core/tests/test_deploy_checks.py        # NEW
apps/core/tests/test_demo_banner.py          # NEW
apps/core/tests/test_production_settings.py  # NEW (or extend existing settings tests)
tools/smoke_registration.py                  # NEW: stdlib load smoke test
docs/operations/staging-runbook.md           # NEW
docs/operations/security-checklist.md        # NEW
docs/manuals/manual-personal-upg.md          # NEW (es-PE)
docs/manuals/guia-director.md                # NEW (es-PE)
docs/manuals/registro-capacitacion.md        # NEW (es-PE)
docs/architecture/overview.md                # deployment section, OQ-1/OQ-2 answers
docs/architecture/roadmap.md                 # 003 and 005 status
CLAUDE.md                                    # staging notes (runbook pointer, Render shell)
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
   - Tests for `core.W001`–`W008`, then the checks.
   - The `ALLOWED_HOSTS` test, then `production.py`.
   - `start-web.sh` refusal on Render.
3. **US1 deploy**:
   - `render.yaml` and its validation.
   - Runbook sections: create, secrets, deploy and rollback, expiry.
   - Deploy rehearsal (S1). Its log goes in the runbook.
4. **US3 safety**:
   - Banner tests, then the banner.
   - Security checklist document and its run (S3).
   - Allow-list and Brevo setup.
5. **US2 full flow**:
   - CORS and Turnstile configuration with the frontend team.
   - Seeding from the cron job's shell.
   - End-to-end run (S2), recorded.
6. **US4 scheduler**: observe one morning (S4) and confirm the port-2525 email path.
7. **US6 smoke test**:
   - `tools/smoke_registration.py`, unit-checked locally against Compose.
   - Staging run (S6) and reset.
8. **US5 docs and training**:
   - Runbook completed.
   - Spanish manuals with the frontend team.
   - Runbook drill (S7).
   - Training session and record.
9. **Polish**:
   - Architecture docs, roadmap, `CLAUDE.md`.
   - Quickstart validation log.
   - Quality gates.

## Risks

| Risk | Mitigation |
|---|---|
| `plan: free` rejected for the database in the blueprint | R1 fallback: create the free database in the dashboard with the same name |
| Port 2525 also blocked on the free web service | R5 fallback: SMTP only on the cron job; confirmations sent within ~17 min |
| Frontend not deployed, or Turnstile widget missing, by demo day | S2 can run against a local frontend build pointing at staging; registration on staging still needs the real widget, so this is the critical frontend dependency |
| Cold start during the demo | Warm 2 minutes ahead; upgrade the web plan if needed (R12) |
| Database expires mid-course | Expiry date in the runbook; recreate and reseed in under 1 hour, or upgrade (R11) |
| `NUM_PROXIES` wrong (shared throttle bucket) | S5 detects it; change the env var, no code change |

## Complexity Tracking

No constitution violations to justify.
