# Architecture Overview

Status: **Baseline v1.1**, dated 2026-11-02 and updated 2026-11-30 (staff portal in the frontend, ADR-0009/0010). Format: arc42-lite with C4 diagrams.

This document is the shared architecture that every `/speckit-plan` MUST follow. Detailed
data models and endpoint contracts per feature still live in `specs/NNN-*/`. Decisions are
recorded as ADRs in [`../adr/`](../adr/).

Related: [domain-model.md](domain-model.md) · [api-guidelines.md](api-guidelines.md) ·
[roadmap.md](roadmap.md) · [constitution](../../.specify/memory/constitution.md)

---

## 1. Context and goals

The Unidad de Posgrado (UPG) of FISI–UNMSM attracts about 1,000 prospects per semester through
social media (Facebook, Instagram, LinkedIn, TikTok, paid Meta ads). All of them go to one
WhatsApp number answered by one person and are tracked by hand in Excel. About 250 apply (25%),
and nobody records why the rest drop out.

**Business goal:** no prospect gets lost between their first question and their application,
and the Director can make decisions from data.

### Scope of this repository (backend)

| In scope | Out of scope (MVP) |
|---|---|
| Public REST API used by the public registration form (frontend repo) | Public registration UI and **staff portal UI** (frontend repo, [ADR-0009](../adr/0009-frontend-staff-portal.md)) |
| Data model and business rules for prospects, leads and the funnel | WhatsApp Business API / chatbot integration |
| **Staff REST API** (JWT, [ADR-0010](../adr/0010-staff-api-jwt.md)) used by the frontend staff portal: lead list, Kanban moves, notes, follow-up dates, manual entry | Meta Lead Ads webhook |
| IA and analytics API (feature 002): application-probability predictions, model metrics, per-cycle reports (feature 002); public admission assistant (feature 006). Django admin for superusers and catalogs | Server-side dashboard (the portal computes it from the lead list) |
| Confirmation email to prospects; reminder digests to staff | Payments, exams, enrollment (*matrícula*) |
| Excel import of the 2025 historical data | Integration with institutional systems (SUM, etc.) |
| Local Docker Compose environment for backend and frontend developers; a single **Render staging** deployment with demo data at the end of the MVP ([ADR-0011](../adr/0011-hosting-render.md)) | A **production** environment with real data |

## 2. Quality goals

| Priority | Quality | Scenario / measure |
|---|---|---|
| 1 | **Traceability** | Every stage change and note is recorded with actor and timestamp. Every lost lead has a reason. 100% of leads are in exactly one stage. |
| 2 | **Data protection** | Complies with Ley 29733: explicit consent stored, role-based access, no personal data in logs. |
| 3 | **Usability for staff** | A UPG staff member registers a WhatsApp prospect in under 1 minute and moves a lead between stages in 2 clicks or fewer. |
| 4 | **Performance** | Registration endpoint p95 latency < 500 ms at 10 req/s on a **warm** staging service. The free plan's idle spin-down (about 1 min to wake) is accepted for the demo. (An availability target applies when prod exists.) |
| 5 | **Maintainability** | A new developer runs the project locally in under 15 minutes with one command. FISI IT can take over without the original team. |

Expected load is small: about 2,000 leads per year, a handful of staff users, and bursts after ad
campaigns. **No scaling work beyond a single Render instance is justified.**

## 3. Constraints

- **Time:** 6 weeks, 3 Scrum sprints, 5 developers.
- **Infrastructure:** the FISI datacenter is not available, so the system runs on **Render**,
  where the frontend team already pointed its client (ADR-0011). MVP staging uses the free plans
  and holds demo data only (ADR-0014, Proposed).
- **Stack:** Django + PostgreSQL (from the strategic proposal). See the constitution.
- **Legal:** Ley N.º 29733 and its regulation (DS 016-2024-JUS).
- **Organizational:** one staff member handles intake today. The UI must need almost no training.

## 4. System context (C4 level 1)

```mermaid
flowchart LR
    prospect(["Interesado / Postulante<br/>(public)"])
    staff(["Personal UPG"])
    director(["Director de Posgrado"])
    ti(["Área TI / superuser"])

    subgraph sys["Admissions CRM"]
      fe["Public registration site<br/>Next.js on Vercel (frontend repo)"]
      be["Admissions CRM Backend<br/>(this repo)"]
    end

    social["Facebook / Instagram /<br/>LinkedIn / TikTok / WhatsApp"]
    email["Email provider<br/>(SMTP / API)"]
    turnstile["Cloudflare Turnstile"]

    social -- "ads & posts link to" --> fe
    prospect -- "fills form" --> fe
    fe -- "REST /api/v1 (JSON)" --> be
    be -- "verify token" --> turnstile
    be -- "confirmation & reminder emails" --> email
    email -- "confirmation" --> prospect
    staff -- "staff portal: leads, Kanban, notes" --> fe
    director -- "staff portal: dashboard, CSV" --> fe
    director -- "Django admin: catalogs" --> be
    ti -- "Django admin: users, Excel import" --> be
```

## 5. Containers (C4 level 2)

```mermaid
flowchart TB
    fe["Public site + staff portal (frontend repo)<br/>Next.js static export · Vercel"]
    subgraph render["Render workspace (region: virginia) · render.yaml"]
      direction TB
      api["Free web service: <b>crm-backend-stg</b><br/>Docker · Django + DRF + Django admin<br/>deploy checks → migrate → gunicorn"]
      db[("Free Render Postgres<br/><b>crm-stg</b> · PostgreSQL 16")]
      env["Environment group +<br/>secret env vars"]
      logs["Render logs / metrics"]
    end
    mail["Team Gmail account<br/>Gmail API over HTTPS"]
    team["Team machine<br/>run_scheduled_jobs by hand"]
    ts["Cloudflare Turnstile"]

    fe -- "HTTPS JSON (public + Bearer JWT)" --> api
    api --> db
    api -- "HTTPS" --> mail
    team -- "external DB URL" --> db
    team -- "HTTPS digest" --> mail
    api -- "siteverify" --> ts
    env -. "env vars" .-> api
    api -- "JSON stdout" --> logs
```

A single Docker image serves the free web service. Staging has no cron job: a team machine runs
the scheduler and other one-off commands against the external database URL. There are no workers,
brokers or caches beyond PostgreSQL ([ADR-0014](../adr/0014-free-demo-staging.md), Proposed).

## 6. Building blocks (Django apps)

The project is a modular monolith ([ADR-0001](../adr/0001-modular-monolith-django.md)).

```text
config/                     # Django project: settings/, urls.py, wsgi.py, asgi.py
  settings/
    base.py                 # shared settings, read from env
    local.py                # docker compose dev
    test.py                 # pytest
    production.py           # any deployed environment on Render (staging in the MVP)
apps/
  core/                     # base models (timestamps), error handler, logging, health checks, request ID
  accounts/                 # custom User, roles (Groups), permissions, JWT auth endpoints
  catalog/                  # Program, AdmissionCycle
  leads/                    # Prospect, Lead, StageTransition, FollowUpNote, Stage/Channel/LossReason enums,
                            #   funnel state machine,
                            #   dedup, staff API (leads, stage, notes), admin for superusers
  intake/                   # public API (registration, public catalogs), Turnstile, throttling,
                            #   Excel import command
  notifications/            # email adapter, templates, confirmation retry + reminder digest commands
  reporting/                # indicator queries, per-cycle reports API (feature 002)
  ia/                       # features 002 and 006: features, training command, predictions, model metrics, chat
tests/                      # optional cross-app/E2E tests; unit tests live in apps/<app>/tests/
```

**Dependency rules** (each app may only import from the apps listed):

```mermaid
flowchart LR
    intake --> leads
    intake --> catalog
    reporting --> leads
    reporting --> catalog
    notifications --> leads
    notifications --> accounts
    leads --> catalog
    leads --> accounts
    leads --> core
    catalog --> core
    accounts --> core
    intake --> core
    reporting --> core
    notifications --> core
    ia --> leads
    ia --> catalog
    ia --> core
```

- `leads` MUST NOT import from `intake`, `reporting` or `notifications`. When `leads` needs to
  notify another app (for example "lead created, send email"), it uses Django signals or a small
  hook registered in `AppConfig.ready()`.
- `notifications` reads `accounts` for eligible "Personal UPG" digest recipients; Director users
  are excluded even if they also belong to that group.
- Inside each app the layers are `models.py` → `services.py` (writes, business rules) /
  `selectors.py` (reads, queries) → `api/` (DRF views and serializers) and `admin.py`.
  **Views, serializers, admin actions and management commands call services; they never
  update stage fields or create history records directly.**

## 7. Runtime scenarios

### 7.1 Public registration

```mermaid
sequenceDiagram
    autonumber
    participant P as Prospect (browser)
    participant FE as Public site
    participant API as web (DRF)
    participant TS as Turnstile
    participant S as leads.services
    participant DB as PostgreSQL
    participant M as Email provider

    P->>FE: fills form + consent + Turnstile widget
    FE->>API: POST /api/v1/registrations/ {data, turnstile_token}
    API->>API: throttle check (per IP)
    API->>TS: siteverify(token, ip)
    TS-->>API: success
    API->>S: register_lead(data)
    S->>DB: BEGIN, find Prospect by email/phone (dedup)
    S->>DB: upsert Prospect (with consent fields), create Lead(stage=NEW) + StageTransition
    S->>DB: set confirmation_requested_at for an unsent web registration
    S->>S: emit lead_registered signal; notifications registers guarded on_commit callback
    S->>DB: COMMIT
    S-->>API: lead (new or existing)
    API-->>FE: 201 {reference, message} (same response if duplicate)
    API--)M: on_commit: send confirmation email, then set Lead.confirmation_sent_at
```

- The response is **identical for new and duplicate registrations**, so the endpoint cannot be
  used to check whether an email is registered.
- An email failure never fails the registration. The guarded callback logs only a lead reference
  and error class. While `confirmation_sent_at` is empty, `run_scheduled_jobs` retries for up to
  24 hours after the latest qualifying web registration.

### 7.2 Stage change by staff (staff portal)

1. A staff member opens the Kanban board (`/portal/embudo/`) or the lead detail page in the
   frontend portal.
2. They pick a target stage. If it is *No convertido*, a `LossReason` code is required.
3. The portal calls `POST /api/v1/leads/{id}/stage/ {stage, loss_reason}` with a Bearer token.
   The view calls `leads.services.change_stage(lead, to_stage, actor, reason)`.
4. The service locks the lead row (`select_for_update`), checks the transition against the
   **current** stage and the state machine, writes a `StageTransition` and updates `Lead.stage`,
   all in one transaction. It returns the updated lead, which the portal re-renders.
5. If another user moved the lead first and the requested move is no longer allowed, the API
   returns `409 invalid_transition` with a Spanish message. The portal shows the message and
   reloads the list.

### 7.3 Daily reminder digest

On free staging, a team member runs `manage.py run_scheduled_jobs` manually from a machine using
the database's external URL. Each run retries pending confirmations. A digest run at or after
08:00 America/Lima (Mon–Sat), or with `--digest-now`, records one `DigestDelivery` marker per
recipient and day. The command selects leads needing attention (see
[domain-model.md §6](domain-model.md#6-follow-up-rules)). Assigned leads go to eligible "Personal
UPG" staff; unassigned or ineligible assignments go to every eligible member. `--dry-run`
previews counts without writes, and `--digest-now` runs today's digest outside the schedule.

## 8. Deployment view

**The MVP ends with a single Render environment, `staging`, holding demo data only.** During
Sprints 1–3, development runs entirely on local Docker Compose, and the frontend runs in API mode
against it. The Render deployment is rehearsed early in Sprint 3 and finished in the staging
release feature. Production is out of MVP scope.

```mermaid
flowchart LR
    dev["Developer / frontend team"] -- "docker compose up" --> local["local<br/>web + postgres + mailpit"]
    dev -- "PR" --> gh["GitHub"]
    gh -- "Actions (PR and main push):<br/>lint, test, migrations check,<br/>schema check, check --deploy" --> gh
    gh -- "merge to main, checks green<br/>(Render auto-deploy)" --> stg["Free Render staging<br/>web service + Postgres<br/>demo data"]
    fegh["Frontend repo"] -- "Vercel Git integration" --> vercel["Vercel<br/>public site + portal (Next.js)"]
    vercel -. "browser calls<br/>HTTPS/JSON" .-> stg
```

| Environment | Where | Data | When |
|---|---|---|---|
| local | Docker Compose: `web` (Django), `db` (PostgreSQL 16), `mailpit` (local inbox) | seed/demo data from a `seed_demo_data` command | Sprints 1–3, used by backend **and frontend** developers |
| CI | GitHub Actions + PostgreSQL service container | ephemeral | every PR from feature 001 |
| staging | Free Render web service `crm-backend-stg` + free Postgres `crm-stg`; no cron | **demo data only** (no real prospects) | deployed in the staging release feature, then on every merge to `main` |
| prod | — | — | **out of MVP scope.** A later feature adds it before any real use ([§10](#10-risks-and-technical-debt)) |

**Local stand-ins for hosted services**

| Hosted service | Local equivalent |
|---|---|
| Render Postgres | `db` container (same PostgreSQL major version) |
| Email provider | `mailpit` container (SMTP + web inbox at `localhost:8025`) |
| Cloudflare Turnstile | Cloudflare's official **test keys**, which always pass, so the full verification path runs |
| Manual scheduler | Run `manage.py run_scheduled_jobs` from a team machine against the database's external URL |
| Render secret env vars | `.env` file (copied from `.env.example`, never committed) |

The local setup MUST stay as close to the Render service as possible: the same Dockerfile and
start command, gunicorn, `DEBUG` configurable, WhiteNoise, and settings from env vars. That
reduces surprises at the final deploy.

**Staging (MVP end)**

- **Blueprint:** `render.yaml` declares the free web service, the free database and the
  environment group. Secrets are `sync: false` and are entered in the Render dashboard.
- **Region:** `virginia`, for every service and the database. Render has no South American
  region, and a region cannot be changed later.
- **Plans:**
  - free web service (spins down after 15 min idle, about 1 min to wake)
  - free Postgres for the short demo, which expires 30 days after creation and has no backups;
    reseed with `seed_demo_data` if needed
  - no cron job; digest and retries are run manually from a team machine
- **Deploy steps:** Render auto-deploys `main` after GitHub checks pass. The start command runs
  `migrate --noinput` and then gunicorn, because the pre-deploy command needs a paid plan.
  Render's health check uses `/health/ready`.
- **Email:** Gmail API over HTTPS, selected with `EMAIL_BACKEND`; a non-empty allow-list limits
  delivery to approved inboxes. Local development keeps Mailpit.
- **Static files:** WhiteNoise serves the admin's static files from the container. There are no
  user uploads in the MVP; program brochures are URLs.
- **Domain:** the default `onrender.com` URL unless a domain is provided (OQ-2). CORS and
  `CSRF_TRUSTED_ORIGINS` are limited to the frontend and admin origins.
- **Frontend:** the public site and the portal are deployed by the frontend team to **Vercel**.
  The browser calls the API on Render directly over HTTPS/JSON
  (`NEXT_PUBLIC_API_URL`). CORS allows the Vercel production URL, and the **Vercel preview
  deployments** through `CORS_ALLOWED_ORIGIN_REGEXES` limited to the team's Vercel project.
  The Turnstile widget is registered for the production hostname; previews can use the portal
  but cannot submit the public registration form.
- **Data residency:** the data is hosted in the USA. Acceptable for demo data. Before real use,
  the production feature must address cross-border transfer under Ley 29733.

Details: [ADR-0011](../adr/0011-hosting-render.md),
[ADR-0014](../adr/0014-free-demo-staging.md) (Proposed), and the
[staging runbook](../operations/staging-runbook.md).

## 9. Cross-cutting concepts

| Concept | Decision |
|---|---|
| **Configuration** | 12-factor: everything from env vars (`django-environ`). Secrets are Render secret env vars, which the platform injects at runtime. `.env.example` lists every variable. |
| **Authentication** | Staff portal: one JWT access token valid for 8 h, no refresh (demo-data MVP), in the `Authorization` header, [ADR-0010](../adr/0010-staff-api-jwt.md). Django admin: session login (secure, HttpOnly, SameSite=Lax cookies, CSRF). Public API: anonymous, protected by Turnstile + throttling. |
| **Authorization** | Django Groups `Director` and `Personal UPG` with model permissions, plus explicit checks in services. See [domain-model.md §7](domain-model.md#7-roles-and-permissions). |
| **Bot / abuse protection** | Cloudflare Turnstile + DRF throttling backed by the database cache. [ADR-0006](../adr/0006-public-endpoint-protection.md) |
| **Errors** | One JSON error envelope for the API ([api-guidelines.md §5](api-guidelines.md#5-errors)). Domain exceptions (`InvalidTransition`, `StaleStage`, …) map to HTTP codes in one handler. |
| **Logging** | JSON to stdout (python-json-logger), shown in Render's log stream. Every log line carries `request_id`. **No personal data**: log IDs, never names, emails or phones. |
| **Monitoring** | Staging: Render logs and metrics, plus Render's health check on `/health/ready`. Alerting is part of a future prod feature. |
| **Time and locale** | `USE_TZ=True`, stored in UTC, displayed in `America/Lima`. `LANGUAGE_CODE="es"`. Model `verbose_name`s and admin labels are in Spanish; code is in English. |
| **Personal data** | Consent is stored with the text version and a timestamp. A separate opt-in covers promotional messages. Deletion requests (ARCO rights) are handled by anonymizing through a superuser-only service. |
| **Testing** | pytest + pytest-django on PostgreSQL, factory_boy, coverage ≥ 80% on domain apps. [ADR-0007](../adr/0007-testing-strategy.md) |
| **Tooling** | uv (dependencies + lockfile), ruff (lint + format), pre-commit. [ADR-0008](../adr/0008-python-tooling.md) |

## 10. Risks and technical debt

| Risk | Mitigation |
|---|---|
| Contract drift between the portal and the API | OpenAPI contract reviewed by the frontend team before implementation. Contract tests on every endpoint. Mapping register in `specs/001-*/frontend-alignment.md`. |
| Bearer tokens in browser storage (XSS), 8-hour lifetime | Demo-only data on staging, strict CSP on the frontend, immediate effect of user deactivation. Production needs short tokens + refresh or HttpOnly cookies (ADR-0010). |
| Prospects keep using WhatsApp, so staff must type them in by hand | The portal's "Registrar" quick-add, backed by the manual-entry API. The channel field is required so reports stay honest. |
| Email deliverability (spam folder) | Demo staging uses the team Gmail account through the Gmail API and an allow-list. Verify inbox receipt during rehearsal; an institutional sender remains a production decision. |
| Scope creep in 6 weeks | Roadmap with explicit "deferred" items. Constitution principle V. |
| Excel history has inconsistent formats | Import command with dry-run report, idempotent upserts, and rows that fail to import listed in a report. |
| **Hosting problems found only at the final deploy** (database URL and SSL, static files, env/secrets, Turnstile domains, email, cold starts) | Docker setup and start command identical to Render's, `check --deploy` in CI from 001, and a **deploy rehearsal on day 1 of Sprint 3** so there is time to fix problems. |
| Free Render Postgres expires after 30 days and has no backups | Keep staging short-lived and rebuild the disposable demo database from migrations and seed commands if needed. |
| **Staging used with real data by mistake** | Staging is demo-only. Real use requires a prod feature with backups/PITR, real email domain, monitoring/alerts, a retention process and consent text approved by the Director. A banner in the admin header says "Entorno de demostración". |

## 11. Open questions

Tracked here until resolved; each resolution updates the relevant doc or ADR.

| # | Question | Proposed default | Owner |
|---|---|---|---|
| OQ-1 | Staging email provider and sender? | Resolved for demo staging: team Gmail account via Gmail API over HTTPS, restricted by allow-list (ADR-0014, Proposed). Institutional production sender remains a future decision | Director / TI |
| OQ-2 | Domain for the staging API and admin? | Resolved for demo staging: Render's default `onrender.com` URL | TI |
| OQ-3 | Who pays for and owns the Render workspace after the course? | Team workspace during the course, then handed over to FISI TI | Director |
| OQ-4 | Data retention period for prospects who never applied? | 2 years after the last activity, then anonymize | Director |
| OQ-5 | Columns and sample of the 2025 Excel file | Needed before planning the Excel import feature (004) | UPG staff |
| OQ-6 | Final list of funnel stages and loss reasons | See domain-model.md (proposed) | Director |
