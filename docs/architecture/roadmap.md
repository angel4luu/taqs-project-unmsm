# Roadmap: Spec Kit Features

Status: **Baseline v1 (proposed)**, dated 2026-11-02.

This roadmap maps the three sprints in the strategic proposal to Spec Kit features. Each feature
goes through `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` →
`/speckit-analyze` → `/speckit-implement`, on its own branch `NNN-short-name`.

Features are vertical slices. During the sprints everything runs **locally with Docker Compose**,
and each feature is demoed from a local environment at its sprint review. The only cloud
deployment is **GCP staging with demo data at the end of the MVP** (feature 008). Production is out
of MVP scope.

---

## Sprint 1: Foundations and capture (weeks 1–2)

### 001-project-foundation
Walking skeleton that every later feature builds on. No business logic.
- Django project layout and apps from [overview.md §6](overview.md#6-building-blocks-django-apps).
- Settings split and env configuration, `.env.example`.
- Production-like Dockerfile (gunicorn, WhiteNoise) and **Docker Compose** with `web`, `db`
  (PostgreSQL 16) and `mailpit`, plus a `seed_demo_data` command. The frontend team uses this to
  run the API locally.
- uv, ruff, pre-commit, pytest + pytest-django + factory_boy, coverage.
- Core: the error envelope handler, request-ID middleware, JSON logging, `/health/live` and
  `/health/ready`.
- drf-spectacular schema and Swagger UI (local).
- GitHub Actions **CI only** (lint, tests on PostgreSQL, migrations check, schema check,
  `check --deploy` with production settings). There is no CD yet.
- A short "Local setup" guide in the README, written for frontend developers too.
- **Done when:** `docker compose up` on a clean machine serves `/health/ready` = 200 and Swagger UI
  in under 15 minutes, and a PR runs CI green.

### 002-catalogs-and-staff-access
- Custom `User`, the `Director` and `Personal UPG` groups with permissions, and admin at `/gestion/`.
- `Program` and `AdmissionCycle` models, admin, and seed data (data migration).
- Public `GET /api/v1/programs/` and `/api/v1/admission-cycles/current/`.
- **Done when:** a Director user logs into the local admin, manages programs and cycles, and the
  frontend, running against the local backend, can list programs.

### 003-public-registration
- `Prospect` (with consent fields), `Lead` (initial stage `NEW`) and `StageTransition` (initial
  record). `Stage`, `Channel` and `LossReason` enums.
- `POST /api/v1/registrations/` and `GET /api/v1/channels/`.
- Deduplication rules ([domain-model.md §9](domain-model.md#9-deduplication)).
- Turnstile verification and throttling.
- Read-only lead list in the admin.
- **Done when:** a registration from the local frontend shows up in the admin, duplicates are
  handled, and bots and floods are rejected (Turnstile test keys + throttling).

## Sprint 2: CRM and funnel (weeks 3–4)

### 004-lead-pipeline
- Funnel state machine service (`change_stage`) with history, loss reasons and conflict
  detection.
- Admin: lead list with filters, **Kanban board** (columns per stage, "move to" action, loss
  reason form), and lead detail with read-only history.
- **Manual lead entry** by staff ("quick add", channel required, dedup applied). Lead assignment
  (`assigned_to`).
- **Done when:** a staff member registers a WhatsApp prospect and moves it through every stage up
  to admitted or lost, and the history is complete.

### 005-follow-up-notes-and-notifications
- `FollowUpNote` (append-only) as an admin inline, plus `last_activity_at` and
  `first_contacted_at`.
- Email adapter, `Lead.confirmation_sent_at`, and the **confirmation email** to prospects (on_commit,
  retry job).
- **Daily reminder digest** (`send_followup_reminders`) with Cloud Scheduler and a Cloud Run job.
  "Sin atender" and stale flags shown in the admin.
- **Done when:** a local registration delivers a confirmation email to Mailpit, and running the
  reminder command by hand lists the stale leads in the digest.

## Sprint 3: Testing and release (weeks 5–6)

### 006-director-reports
- Indicator selectors ([domain-model.md §8](domain-model.md#8-indicators-director-reports)),
  admin report pages with filters, and CSV export (Director only).
- **Done when:** the Director sees conversion, channels, response time and loss reasons for the
  current cycle.

### 007-excel-import
- `import_leads_xlsx` management command: column mapping, `--dry-run`, idempotent upserts, and an
  error report. Requires a sample file (open question OQ-5).
- **Done when:** a sample of the 2025 Excel file loads locally, with a reconciliation report. Real
  personal data never goes to staging; use an anonymized sample there.

### 008-mvp-staging-release
- **Deploy rehearsal on day 1 of Sprint 3**, before the other Sprint 3 features are finished:
  - GCP project and IAM, Artifact Registry
  - Cloud SQL `crm-stg` and Cloud Run `crm-backend-stg`
  - Secret Manager and Workload Identity Federation
  - the `migrate` job
- Continuous deployment: merge to `main` → build → migrate → deploy staging → smoke test.
- Cloud Scheduler + Cloud Run jobs for the reminder and retry commands. Email provider in sandbox
  or allow-list mode.
- An "Entorno de demostración" banner in the admin, and demo data loaded with `seed_demo_data`.
- End-to-end test of the full flow on staging with the frontend, a security checklist
  (`check --deploy`, headers, CORS), and a load smoke test of the registration endpoint.
- A runbook in `docs/operations/`, the UPG staff manual for the admin and the Director guide for
  the reports, in `docs/manuals/`.
- **Done when:** the full flow (public form → admin Kanban → reports) is demoed on GCP staging,
  and UPG staff have been trained on it.

---

## Deferred after the MVP (explicitly out of scope)

- **Production environment** for real use: PITR backups, real email domain, alerting, a
  retention process, and consent text approved by the Director
- JWT-authenticated staff API and a frontend staff portal ([ADR-0003](../adr/0003-authentication.md))
- WhatsApp Business API / chatbot intake
- Meta Lead Ads webhook
- Prospect merge tool, two-factor authentication for the admin
- Grade-process tracking (*trámites de grados*) and academic management reports, which were
  priorities 2 and 3 of the diagnosis

## Dependencies and parallel work

```mermaid
flowchart LR
    f001[001 foundation] --> f002[002 catalogs & access]
    f002 --> f003[003 public registration]
    f003 --> f004[004 lead pipeline]
    f004 --> f005[005 notes & notifications]
    f004 --> f006[006 reports]
    f003 --> f007[007 excel import]
    f005 --> f008[008 MVP staging release]
    f006 --> f008
    f007 --> f008
```

- 002's models can start in parallel with the end of 001 once the project layout is merged.
- In Sprint 2, 005's email adapter can be built in parallel with 004.
- In Sprint 3, 006 and 007 are independent, so they can be split across developers.
- **Contract-first with the frontend:** the OpenAPI contracts for 002 and 003 should be agreed
  with the frontend team in week 1, so both repos progress in parallel.
