<!--
Sync Impact Report
- Version: 1.1.0 → 1.2.0 (MINOR: one bounded public assistant endpoint)
- Modified:
  - IV. Personal Data Protection: permits `/api/v1/ia/chat/` with rate, size, privacy and cost
    limits; registration alone requires a bot check; also lists staff sign-in and health checks
    as public (closes feature 001's recorded deviation D1)
  - Technology Stack › Auth: default permission is the staff role check (closes 001's D5)
  - Technology Stack › Auth: distinguishes registration from the assistant
- Driven by: feature 006 and ADR-0012 (accepted 2026-12-06)
- Approval: ratified 2026-12-06 by Angela (project lead) with a single approval, waiving the two-approval rule in Governance for this amendment; recorded so the team can review or object
- Follow-up: account-specific privacy and cross-border transfer review before Gemini is
  enabled for visitors (feature 006 T052)
-->
# Posgrado FISI Admissions CRM — Backend Constitution

## Core Principles

### I. API-First Backend

This repository is the **backend**. The public registration site and the **staff portal** used
by UPG staff and the Director live in a separate frontend repository (ADR-0009). This backend
also serves the **Django admin**, for superusers and catalog management only.

- Every capability the frontend uses MUST be exposed through a versioned REST API under
  `/api/v1/`.
- The OpenAPI schema generated from the code is the contract with the frontend. Every endpoint
  MUST appear in it with request/response schemas, error shapes and auth requirements.
- The frontend's existing API client (field names, value codes, response shapes) is the
  reference contract. The backend adapts to it, and any change the frontend must make MUST be
  agreed with the frontend team and recorded in the feature spec.
- Breaking API changes (removed fields, changed semantics, renamed routes) MUST go to a new API
  version or be agreed with the frontend team and recorded in the feature spec.
- The only HTML this backend renders is the Django admin, used by superusers (TI) and by the
  Director for catalogs. It MUST NOT render public pages or duplicate the staff portal's
  screens (Kanban, dashboard).
- The API, admin forms and actions, and management commands MUST call the same domain services.
  No business rule may exist only in the admin or only in the API.
- API errors MUST use one consistent JSON envelope with user-facing messages in Spanish.

*Rationale*: Two repos evolve in parallel inside a six-week window. A stable contract lets them
integrate without blocking each other. A shared service layer keeps the admin, the API and
the commands consistent.

### II. No Lead Gets Lost (Traceability)

The product goal is that "ningún interesado se pierda, desde que pregunta hasta que postula".

- Every prospect (*interesado*) MUST be recorded with its acquisition channel (Facebook,
  Instagram, LinkedIn, TikTok, WhatsApp, web form, front desk, other) and program of interest.
- Every prospect MUST always be in exactly one explicit funnel state. State changes MUST go
  through a single domain service that enforces allowed transitions.
- Every state change and every follow-up note MUST be stored in an append-only history with
  actor, timestamp, previous state and new state. History records MUST NOT be edited or deleted
  through the API.
- Moving a prospect to a lost or non-converted state MUST require a reason from a defined
  catalogue (plus optional free text), so non-conversion causes can be reported.
- Duplicate detection (by normalized email and phone) MUST run on prospect creation.
- The data model MUST make the Director's indicators computable with queries: volume by
  channel and period, conversion rate per stage, response time, and non-conversion reasons.

*Rationale*: The diagnosis found ~1,000 prospects per cycle, ~250 applicants (25%), and no
record of why the rest drop out. Traceability is the core value, not an add-on.

### III. Test-First for Domain Rules (NON-NEGOTIABLE)

- Funnel state transitions, duplicate detection, permissions, and indicator calculations MUST
  be developed test-first: write the test, see it fail, then implement.
- Every API endpoint MUST have contract tests covering success, validation errors, and
  authorization failures.
- Tests run with `pytest` against PostgreSQL (not SQLite) so behaviour matches production.
- A pull request MUST NOT be merged with failing tests or with coverage of domain apps
  below 80%.

*Rationale*: Domain rules decide whether a lead is lost or counted. They are cheap to test
and expensive to get wrong in front of the Director.

### IV. Personal Data Protection & Least Privilege

Prospects' personal data is covered by Peru's Ley N.º 29733 (Personal Data Protection Law).

- Public registration MUST capture explicit, timestamped consent to data processing. Records
  without consent MUST NOT be stored.
- Access MUST be role-based. Initial roles are Director de Posgrado (read all, reports) and
  UPG staff (manage prospects). Public endpoints MUST be limited to registration, the
  admission assistant at `/api/v1/ia/chat/`, staff sign-in and health checks. Registration, the
  assistant and sign-in MUST be rate-limited and protected against abuse; health checks MUST
  expose no data. Registration requires a bot check. The assistant MUST limit message size and
  conversation length, have no access to prospect or staff data, redact common identifiers
  before any provider call, and fall back to approved public admission facts when the provider
  is unavailable or its spending cap is reached. Visitor messages and answers MUST NOT be
  persisted or logged by this backend.
- Personal data (names, emails, phones, document numbers) MUST NOT appear in logs, error
  messages, or analytics exports beyond what the role is allowed to see.
- Secrets MUST come from environment variables (Render secret env vars when deployed) and MUST NEVER be
  committed. Deployed environments run with `DEBUG=False`, HTTPS only, and strict CORS limited to the
  frontend origins.

*Rationale*: This is a public university handling applicants' data. A leak or misuse
causes institutional and legal harm far beyond the MVP's scope.

### V. MVP Simplicity

- The delivery window is three two-week Scrum sprints. Every feature MUST trace to the
  prioritized MVP (admission and prospect follow-up) or be explicitly deferred.
- Use a single Django project (a modular monolith split into Django apps by domain). No
  microservices, message brokers, or extra datastores unless a spec shows the need.
- Prefer built-in Django and Django REST Framework features over custom code or new libraries.
  Every new dependency MUST be justified in the plan.
- External integrations (WhatsApp, Meta Ads, institutional systems, the existing chatbot) MUST
  sit behind an adapter interface and are out of MVP scope unless a spec includes them.

*Rationale*: Scope creep is the main risk of a six-week academic delivery. Simple code is
also easier for UPG and FISI IT to take over afterwards.

## Technology Stack & Constraints

- **Language/Framework**: Python 3.12+, Django 5.2 LTS, Django REST Framework.
- **API documentation**: OpenAPI 3 generated with drf-spectacular.
- **Database**: PostgreSQL 16+. All schema changes go through Django migrations. Migrations
  MUST be reversible or explicitly documented as irreversible.
- **Auth**: The staff API uses JWT access tokens valid for one 8-hour shift, with no refresh in
  the demo-data MVP (ADR-0010). The Django admin uses session authentication. Public API views
  are anonymous and must opt in explicitly. Registration uses Cloudflare Turnstile and
  throttling; the admission assistant uses throttling, bounded input and a spending cap because
  its existing frontend widget has no bot-check token. The DRF default permission is the staff
  role check (authenticated and in a staff group; deny by default).
- **Background work**: Management commands run from a Render cron job (ADR-0011). No Celery,
  Redis or broker without a new ADR (ADR-0005).
- **Deployment**: Render (web service from the Docker image, Render Postgres, cron job, declared
  in `render.yaml`), because the FISI datacenter is not available and the frontend targets
  Render (ADR-0011). The app is containerized with Docker and configured 12-factor style through
  environment variables.
- **Locale**: Timezone `America/Lima`, datetimes stored in UTC. User-facing messages in Spanish
  (es-PE). Code, identifiers, commits and technical docs in English.
- **Observability**: Structured (JSON) logging in production with request IDs and no personal
  data. A health-check endpoint is required for the platform.
- **Data migration**: Historical prospect data exists only in Excel (from 2025). Any import
  MUST be an idempotent management command with a dry-run mode.

## Development Workflow & Quality Gates

- **Spec-Driven Development**: Every feature follows Spec Kit: `/speckit-specify` →
  `/speckit-clarify` (when ambiguous) → `/speckit-plan` → `/speckit-tasks` →
  `/speckit-analyze` → `/speckit-implement`. Specs live under `specs/NNN-feature-name/`.
- **Architecture baseline**: Every plan MUST follow `docs/architecture/` (overview, domain
  model, API guidelines) and every `Accepted` ADR in `docs/adr/`. Deviating from one requires a
  new ADR in the same pull request. The feature order follows `docs/architecture/roadmap.md`.
- **Branching**: One branch per feature named `NNN-feature-name`, created from `main`.
  Direct pushes to `main` are not allowed.
- **Code review**: Every pull request needs approval from at least one other team member, who
  checks it against this constitution.
- **Automated gates** (CI and local before pushing): `ruff check`, `ruff format --check`,
  `pytest` with coverage, `python manage.py makemigrations --check --dry-run`, and an OpenAPI
  schema generation with no warnings.
- **Commits**: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`,
  `refactor:`).
- **Sprint alignment**: Feature 001 (frontend integration API) is delivered by user story: the
  foundation, public registration and staff access in Sprint 1, and the funnel and notes in
  Sprint 2. Sprint 3 covers IA and analytics, notifications, Excel import and the MVP staging
  release. `docs/architecture/roadmap.md` holds the detail.
- **Environments**: All development runs locally with Docker Compose. The MVP ends with a single
  Render staging environment that holds **demo data only**; real prospect data MUST NOT be loaded
  there. Production is a future feature with its own ADR.

## Governance

- This constitution overrides other practices and guidelines in this repository. When they
  conflict, the constitution wins until it is amended.
- Amendments are made through a pull request that edits this file, explains the change and its
  impact, and is approved by at least two team members.
- Versioning follows semantic versioning: MAJOR for removing or redefining principles, MINOR for
  adding principles or sections, PATCH for clarifications.
- Every `/speckit-plan` MUST pass the Constitution Check. Any violation MUST be recorded in the
  plan's Complexity Tracking table with a justification and the simpler alternative that was
  rejected.
- Runtime development guidance for AI agents lives in `CLAUDE.md` and MUST stay consistent
  with this document.

**Version**: 1.2.0 | **Ratified**: 2026-11-02 | **Last Amended**: 2026-12-06

*Amendment record (1.2.0)*: approved by Angela (project lead) alone, as a recorded exception to
the two-approval rule above. The rule itself is unchanged and applies to later amendments.
