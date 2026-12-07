# Implementation Plan: Frontend Integration API

**Branch**: `001-frontend-integration-api` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-frontend-integration-api/spec.md`, plus the
contract approved by the frontend team ([frontend-alignment.md](frontend-alignment.md) §3).

## Summary

Build the first slice of the backend so the existing Next.js frontend (public form and staff
portal) runs on real data **with no frontend code changes other than the Turnstile widget**:

- public and quick-add registration
- staff JWT login
- the current cycle's full lead list, with notes and history
- funnel moves, notes and follow-up dates

The approach:

- A Django 5.2 modular monolith with a service layer. Every write goes through `leads.services`.
- DRF serializers shaped exactly like the frontend's `mapeo.ts`, documented by drf-spectacular,
  and checked against a hand-written OpenAPI contract.
- PostgreSQL constraints for deduplication and the one-open-lead rule.
- A Docker setup identical to the future Render service.

The foundational work (project skeleton, CI, error envelope, health checks) is the first phase.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Django 5.2 LTS, Django REST Framework, drf-spectacular,
djangorestframework-simplejwt, django-cors-headers, django-environ, psycopg 3, phonenumberslite,
gunicorn, whitenoise, python-json-logger. Dev: pytest, pytest-django, pytest-cov, factory-boy,
openapi-core, ruff, pre-commit. Managed by uv (R2).

**Storage**: PostgreSQL 16. The database cache table backs the throttles.

**Testing**: pytest on PostgreSQL (ADR-0007):

- service tests, written test-first
- API contract tests validated with openapi-core
- a test that checks the generated schema includes `contracts/openapi.yaml`
- admin smoke tests

**Target Platform**: Linux container (Docker). Local via Docker Compose. Render web service later
(feature 005, ADR-0011).

**Project Type**: web service (REST API + Django admin)

**Performance Goals**:

- registration p95 < 1 s on a warm server (SC-002)
- the full current-cycle list (about 1,000 leads with notes and history) in < 2 s, with a
  constant 3 data queries plus the auth lookups (user and groups) (SC-007, T076)

**Constraints**:

- response shapes fixed by the frontend contract
- request body ≤ 10 KB
- no personal data in logs
- Turnstile fails closed
- 8-hour JWT
- free-plan Render later: no pre-deploy step, so migrations run in the start command

**Scale/Scope**: about 1,000 prospects per cycle and about 2,000 per year, fewer than 10 staff
users. 6 endpoints plus health checks. 5 apps (`core`, `accounts`, `catalog`, `leads`, `intake`).

No NEEDS CLARIFICATION remains. All unknowns are resolved in [research.md](research.md) R1–R19.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.* Constitution
**v1.1.0** (amendment pending 2 approvals in the PR).

| Principle / rule | How this plan complies | Status |
|---|---|---|
| **I. API-first**: versioned `/api/v1/`, OpenAPI contract, Spanish error envelope, no public HTML, admin limited to superusers and catalogs | All endpoints under `/api/v1/`. `contracts/openapi.yaml` was approved by the frontend team. drf-spectacular `--fail-on-warn` and an inclusion test. One exception handler (R13). The admin only covers users, catalogs and a read-only lead view (R18). | ✅ |
| **I. The frontend client is the reference contract** | Field names and codes are taken from `mapeo.ts` (alignment register §3). The only frontend change is recorded in the spec. | ✅ |
| **I. Same services for API, admin and commands** | `register_lead`, `change_stage`, `add_note` and `set_follow_up` are used by views, `seed_demo_data` and the admin (R4, R17, R18) | ✅ |
| **II. Channel + program recorded; one explicit stage; single transition service; append-only history with actor; loss reason required; dedup on creation; indicators computable** | `Lead.channel` is required. The stage changes only in `change_stage`, with a row lock (R7). `StageTransition` and `FollowUpNote` refuse updates, have no delete paths, and store an actor snapshot. A database check ties `lost` to a reason. Dedup runs in `register_lead`, backed by constraints (R6). Timestamps and transitions allow indicator queries (002). "Por definir" is a null program, which the constitution allows as "program of interest pending". | ✅ |
| **III. Test-first for transitions, dedup, permissions; contract tests for every endpoint; PostgreSQL; ≥ 80% coverage** | The tasks phase orders tests before implementation for the state machine, normalization, dedup, role checks and quick-add branching. Every endpoint has success, validation and auth cases. CI uses PostgreSQL 16. | ✅ |
| **IV. Consent required and timestamped; role-based access; public endpoints limited to registration, rate-limited and bot-protected; no personal data in logs or errors; secrets from env; DEBUG off, HTTPS, strict CORS** | `consent` must be true, and the server stamps the time and version (R11). Groups decide roles, and staff views require a staff role (default permission `IsStaffRole`, deny by default; role matrix in FR-013). Only registration and login are public (plus health), both throttled, and registration requires Turnstile (R12). JSON logs never include bodies (R15). django-environ. `check --deploy` in CI. CORS allowlist without credentials (R14). | ✅ |
| **V. Simplicity: modular monolith, justified dependencies, no broker, integrations behind adapters** | One project, 5 apps. Every dependency is justified in R2. No Celery or Redis. Turnstile sits behind an adapter with a fake for tests. | ✅ |
| **Architecture baseline + Accepted ADRs** | Follows overview §6 layout and dependency rules, domain-model v1.1, api-guidelines v1.1 (including the documented unpaginated `/leads/` exception), ADR-0001, 0005, 0006, 0007 and 0009–0011. **ADR-0008 (uv + ruff) is confirmed → Accepted** in this branch. | ✅ |
| **Quality gates**: ruff, format, pytest + coverage, `makemigrations --check`, schema without warnings | Wired in CI in the foundational phase (quickstart §2) | ✅ |
| **Environments**: local Docker Compose; demo data only on staging | `seed_demo_data` refuses to run unless `DEMO_DATA_ALLOWED`. No real data in fixtures. | ✅ |

**Post-design re-check (after Phase 1)**: ✅ no unrecorded violations. Four literal deviations
from the constitution's wording were found by `/speckit-analyze` (D1, D2, D3, D5) and are recorded
in [Complexity Tracking](#complexity-tracking). Two more design choices worth recording, neither
of which is a constitution violation:

1. The unpaginated `GET /leads/`. It is a guideline exception, documented in api-guidelines §4.
2. The split-match dedup rule now reuses the email-matched prospect instead of creating a new one.
   The spec and domain model were updated (R6). It still satisfies principle II, since dedup runs
   on creation.

## Project Structure

### Documentation (this feature)

```text
specs/001-frontend-integration-api/
├── spec.md                 # /speckit-specify
├── frontend-alignment.md   # gap register + approved contract (§3) + pending doc tasks (§6)
├── plan.md                 # this file
├── research.md             # Phase 0 (R1–R19)
├── data-model.md           # Phase 1
├── quickstart.md           # Phase 1
├── contracts/
│   └── openapi.yaml        # Phase 1, approved contract (validated with openapi-spec-validator)
├── checklists/
│   └── requirements.md     # spec quality checklist
└── tasks.md                # /speckit-tasks (not created here)
```

### Source Code (repository root)

```text
pyproject.toml  uv.lock  .python-version  .pre-commit-config.yaml
.env.example    Dockerfile  docker-compose.yml  bin/start-web.sh
.github/workflows/ci.yml
manage.py
config/
├── settings/{base,local,test,production}.py
├── urls.py                      # /api/v1/, /api/schema/, /api/docs/, /gestion/, /health/*
└── wsgi.py  asgi.py
apps/
├── core/                        # TimeStampedModel, exceptions.py (envelope), middleware (request ID),
│   │                            #   logging, health views, permissions base
│   └── tests/
├── accounts/                    # User, services.role_for, api/ (token view + serializer),
│   │                            #   throttles.LoginAccountThrottle, admin, migrations (groups)
│   └── tests/
├── catalog/                     # Program, AdmissionCycle, services.set_current_cycle, admin,
│   │                            #   data migration (7 programs, 2027-I)
│   └── tests/
├── leads/                       # domain.py (enums, TRANSITIONS), normalization.py, models.py,
│   │                            #   services.py, selectors.py, api/ (serializers, views: list, stage,
│   │                            #   notes, patch), admin (read-only), management/commands/seed_demo_data.py
│   └── tests/                   #   test_domain, test_normalization, test_services_*, test_api_*, factories
└── intake/                      # api/ (registration view + serializer), turnstile.py (adapter + fake),
    │                            #   throttles
    └── tests/
tests/
└── contract/                    # test_schema_includes_contract.py
```

**Structure Decision**: a single Django project as in overview §6 and ADR-0001. Dependency rules:
`intake → leads, catalog, accounts, core`; `leads → catalog, accounts, core`;
`catalog/accounts → core`. Cross-app tests live in `tests/contract/`. `notifications`,
`reporting` and `ia` are created by features 003 and 002.

## Delivery increments (input for /speckit-tasks)

| Phase | Content | Exit check (quickstart) |
|---|---|---|
| Setup | uv project, ruff, pre-commit, settings, `core.TimeStampedModel`, `accounts.User`, Dockerfile, compose, start script, `.env.example`, CI, smoke test | Phase 1 checkpoint, §2 gates |
| Foundational | core (envelope, request ID, logging, health), accounts groups + roles, catalog + seed migration, schema/docs, contract-inclusion test, admin | Swagger lists the contract paths |
| US1 (P1) | normalization, `register_lead` (dedup, consent, public id), Turnstile, throttles, registration view (anonymous path) | S1–S1g |
| US2 (P1) | token view (frontend payload, role), login throttles, JWT auth defaults, CORS | S2 |
| US3 (P2) | domain transitions, `change_stage`, selectors + Lead serializer, list and stage views, quick-add branch, `seed_demo_data` | S3a–S3g |
| US4 (P2) | `add_note`, first-contact rule, `set_follow_up`, notes and PATCH views | S4 |
| Polish | logging audit for personal data, `check --deploy`, CORS tests, end to end with the frontend, CLAUDE.md "Commands" section | S5, §4 |

## Pending (outside this plan, tracked in frontend-alignment.md §6)

- Architecture deck and diagram refactor (container, deployment, layers, ERD) to match ADR-0009,
  ADR-0010, ADR-0011 and this data model
- Figma review by someone with access
- Two approvals for constitution v1.1.0

## Complexity Tracking

Four deviations from the literal wording of constitution v1.1.0, found by `/speckit-analyze`.
Each is **pending team decision / constitution PATCH** (Governance: two approvals).

| ID | Deviation | Constitution text | Justification | Simpler alternative rejected | Status |
|---|---|---|---|---|---|
| D1 | `POST /api/v1/auth/token/` and `/health/live`, `/health/ready` are public, besides registration | IV: "Public endpoints MUST be limited to registration and MUST be rate-limited and protected against bots" | Sign-in cannot require a credential. Login is throttled per IP (`5/min`) and per account (`10/hour`) and returns one generic error (T050, T051). Health checks expose no data and are needed by the platform (constitution, Observability). | Turnstile on login: needs a frontend change to the sign-in screen, which the spec rules out (only the registration widget is agreed). | Addressed in the proposed constitution v1.2.0 (feature 006), pending two approvals |
| D2 | `Channel` has the 7 contract values `facebook, instagram, linkedin, tiktok, whatsapp, web, referral`; no `front_desk` or `other` | II: channels "Facebook, Instagram, LinkedIn, TikTok, WhatsApp, web form, front desk, other" | The frontend client (`mapeo.ts`) is the reference contract (constitution I) and sends only these 7 values. | Adding `front_desk`/`other` now: changes the approved contract without frontend agreement. | Pending team decision / constitution PATCH |
| D3 | No free-text field on the loss reason; staff write the free-text detail as a `FollowUpNote` at the same time as the move to `lost` | II: lost requires "a reason from a defined catalogue (plus optional free text)" | The contract's `StageChangeRequest` has only `stage` and `loss_reason`. The note keeps the text in the append-only log with author and time. | A `loss_detail` field: changes the approved contract and the frontend. | Pending team decision / constitution PATCH |
| D5 | The DRF default permission is `IsStaffRole` (authenticated and in `Director` or `Personal UPG`), not `IsAuthenticated` | Technology Stack › Auth: "DRF defaults to `IsAuthenticated`" | Stricter than the constitution: deny by default for authenticated users with no role (FR-013). CLAUDE.md already states it. | `IsAuthenticated`: lets a role-less account call staff endpoints. | Addressed in the proposed constitution v1.2.0 (feature 006), pending two approvals |
