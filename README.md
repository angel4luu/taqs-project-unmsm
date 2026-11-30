# Posgrado FISI Admissions CRM — Backend

REST API backend for the admissions and prospect follow-up system (**Admisión y seguimiento de
interesados**) of the Unidad de Posgrado, Facultad de Ingeniería de Sistemas e Informática,
Universidad Nacional Mayor de San Marcos (UNMSM).

> The public registration site and the staff portal live in a separate frontend repository
> ([posgrado-fisi-crm.vercel.app](https://posgrado-fisi-crm.vercel.app/)). This repo contains the
> public and staff REST APIs, the data model and business rules, and a Django admin for
> superusers and catalog management.

## Problem

Today, prospects for the graduate programs arrive through Facebook, Instagram, LinkedIn and
TikTok. All of them are sent to one WhatsApp number answered by one person. Follow-up is manual,
data is kept in Excel, and nobody records why about 75% of the ~1,000 prospects per semester
never apply. There are no reports and the staff is overloaded.

## Goal

Make sure no prospect gets lost between their first question and their application:

- **Single registration form** that stores each prospect with their channel and program of
  interest, and explicit data-processing consent.
- **CRM for UPG staff**: funnel states (Kanban), follow-up notes, reminders, and duplicate
  detection.
- **Traceability**: full history of state changes and the reason for each non-conversion.
- **Reports for the Director**: prospects by channel, conversion per stage, response times,
  and non-conversion reasons.

## Tech stack

| Area | Choice |
|---|---|
| Language / framework | Python 3.12, Django 5.2 LTS, Django REST Framework |
| Staff UI | Next.js staff portal (frontend repo) over a JWT-authenticated staff API; Django admin for superusers and catalogs |
| API contract | OpenAPI 3 (drf-spectacular) |
| Database | PostgreSQL 16 |
| Public form protection | Cloudflare Turnstile + DRF throttling |
| Background jobs | Management commands run by one Render cron job |
| Testing / quality | pytest, pytest-django, factory_boy, ruff, uv |
| IA / ML | scikit-learn (application-probability model, feature 002) |
| Environments | Local Docker Compose during the sprints. Render staging (web service + Postgres + cron, demo data) at the end of the MVP. No production in the MVP |

## Architecture

- [Architecture overview](docs/architecture/overview.md): context, C4 diagrams, deployment,
  cross-cutting concerns, open questions
- [Domain model](docs/architecture/domain-model.md): glossary, entities, funnel state machine,
  roles, indicators
- [API guidelines](docs/architecture/api-guidelines.md): conventions for every endpoint
- [Roadmap](docs/architecture/roadmap.md): Spec Kit features 001–005 by sprint
- [Architecture Decision Records](docs/adr/README.md)
- [Architecture deck (PDF, Spanish)](docs/architecture/architecture-deck.pdf): built from
  `architecture-deck.md` with `docs/architecture/build-deck.sh`. Diagrams are in
  [docs/architecture/diagrams/](docs/architecture/diagrams/README.md).

> ⚠️ The deck and the diagrams are **out of date**. They still show the Django admin as the staff
> UI, session auth and Google Cloud. The text docs above, the ADRs and the constitution are
> current (staff portal in the frontend, JWT, Render). See "Pending scopes" below.

## Roadmap (3 two-week Scrum sprints)

| Sprint | Weeks | Focus |
|---|---|---|
| 1. Foundations and capture | 1–2 | Architecture, PostgreSQL data model, registration API, staff login (JWT) |
| 2. CRM and funnel | 3–4 | Staff API for the portal: lead list, Kanban moves, notes, follow-up dates; notifications (week 14: frontend integration) |
| 3. Testing and release | 5–6 | IA and analytics (week 15), Excel import, Render staging deployment (demo data), end-to-end tests, UPG training and manuals |

## How we work: Spec-Driven Development

This project uses [GitHub Spec Kit](https://github.com/github/spec-kit). Each feature goes
through:

1. `/speckit-specify`: write the feature spec (what and why).
2. `/speckit-clarify`: resolve ambiguities.
3. `/speckit-plan`: technical plan, data model, API contracts.
4. `/speckit-tasks`: ordered task list.
5. `/speckit-analyze`: consistency check across artifacts.
6. `/speckit-implement`: build it.

The project's principles are in [`.specify/memory/constitution.md`](.specify/memory/constitution.md).
Feature artifacts are stored in `specs/NNN-feature-name/`.

## Repository layout

```text
.
├── CLAUDE.md          # Guidance for AI coding agents
├── docs/
│   ├── architecture/  # Architecture baseline (overview, domain model, API guidelines, roadmap)
│   ├── adr/           # Architecture Decision Records
│   └── source/        # Diagnosis and strategic proposal (source context, PDF)
├── specs/             # Spec Kit feature specs, plans and tasks (created per feature)
└── .specify/          # Spec Kit config, templates and constitution
```

The Django project layout is defined in the first feature's plan.

## Current status

| Scope | Status | Where |
|---|---|---|
| Architecture baseline, ADRs 0001–0011, constitution v1.1.0 | ✅ Written (constitution amendment needs 2 approvals in the PR) | `docs/`, `.specify/memory/constitution.md` |
| **001 Frontend integration API**: spec, plan, contract, tasks | ✅ Ready to implement. Contract approved by the frontend team (2026-11-30). `/speckit-analyze` has no critical or high findings | [`specs/001-frontend-integration-api/`](specs/001-frontend-integration-api/) |
| 001 code | ✅ Implemented: T001–T081 in [`tasks.md`](specs/001-frontend-integration-api/tasks.md). ⏳ Pending: T079 frontend browser check (quickstart §4) | branch `001-frontend-integration-api` |

## Pending scopes

Everything below is decided at the architecture level ([roadmap](docs/architecture/roadmap.md))
but has no spec yet, or is a documentation task left open on purpose.

| Scope | What is missing | How to start |
|---|---|---|
| **001 implementation** | All 81 tasks (Setup → Foundational → US1 registration → US2 login → US3 funnel → US4 notes → Polish) | See "Continuing the implementation" below |
| **002-ia-analytics** | `ia` and `reporting` apps: prediction model (scikit-learn), `GET /ia/predictions/`, `GET /ia/model/`, `GET /reports/overview/`, trained on synthetic past cycles until 004. Until then the portal's "IA y Analítica" page shows its error state | Spec written: [`specs/002-ia-analytics/`](specs/002-ia-analytics/spec.md), next `/speckit-plan` |
| **006-admission-assistant** | Public chat `POST /ia/chat/` with a language model and FAQ fallback. Needs a constitution amendment (public endpoint) and an ADR (provider, cost, Ley 29733) | Spec in [`specs/006-admission-assistant/`](specs/006-admission-assistant/spec.md) |
| **003-notifications** | Confirmation email, daily reminder digest, `run_scheduled_jobs` for the Render cron job | `/speckit-specify` with the 003 section of the roadmap |
| **004-excel-import** | `import_leads_xlsx` command (dry run, idempotent). Blocked until we get a sample of the 2025 Excel file (OQ-5) | `/speckit-specify` once the sample arrives |
| **005-mvp-staging-release (deployment)** | `render.yaml`, Render web service + Postgres 16 + cron job (region `virginia`), secrets, CORS and Turnstile hostnames for Vercel, frontend `NEXT_PUBLIC_API_URL`, demo seed, runbook and manuals. Nothing is deployed yet | `/speckit-specify` at the start of Sprint 3 ([ADR-0011](docs/adr/0011-hosting-render.md)) |
| **Docs and figures refactor** | Update the architecture deck (md + PDF) and the container, deployment, layers and ERD diagrams (`.eraser`, `.mmd`, PNG) to match ADR-0009/0010/0011 and the 001 data model | Checklist in [`frontend-alignment.md` §6](specs/001-frontend-integration-api/frontend-alignment.md) |
| **Figma check** | Someone with access to the Figma file confirms no screen is missing from the frontend repo | `frontend-alignment.md` §6 |
| **Director validations** | The 6 loss reasons (add "No aprobó examen/entrevista"?), the consent text (`v1-2026-11`) and the 48-hour "unattended" threshold | Ask the Director; record the answer in the spec |
| Frontend change | Add the Cloudflare Turnstile widget to the public form (the only required frontend change) | Frontend team, `frontend-alignment.md` §5 |

Out of the MVP entirely: production environment, refresh tokens, WhatsApp/Meta integrations,
prospect merge, 2FA (see the roadmap's "Deferred" section).

## Continuing the implementation (for teammates)

The task list is written so an AI agent or a person can execute it in order.

### 1. Get set up

```bash
git clone git@github.com:angel4luu/taqs-project-unmsm.git && cd taqs-project-unmsm
git checkout 001-frontend-integration-api
```

You need Docker + Docker Compose and [uv](https://docs.astral.sh/uv/) with Python 3.12. For the
AI assistant, pick one:

- **Claude Code** (CLI or VS Code extension): the Spec Kit commands are already in the repo under
  `.claude/skills/`, so nothing else needs installing. Follow step 3A.
- **Any other coding assistant** (GitHub Copilot agent mode, Cursor, Windsurf, Codex, Gemini CLI,
  or Claude Code without using the commands): no Spec Kit needed. Follow step 3B with a plain
  prompt. Use a tool that can read and edit files in the repo; a web chat that can't see the files
  won't work well.

### 2. Read first (15 minutes)

1. [`.specify/memory/constitution.md`](.specify/memory/constitution.md): the non-negotiable rules
   (test-first, append-only history, consent, no personal data in logs).
2. [`specs/001-frontend-integration-api/spec.md`](specs/001-frontend-integration-api/spec.md) and
   [`plan.md`](specs/001-frontend-integration-api/plan.md): what we build and how.
3. [`tasks.md`](specs/001-frontend-integration-api/tasks.md): the 81 tasks, phase by phase, with
   checkpoints.
4. [`contracts/openapi.yaml`](specs/001-frontend-integration-api/contracts/openapi.yaml): the API
   the frontend already speaks. **Do not change it** without the frontend team's approval.

### 3A. Run the tasks with Claude Code and Spec Kit

Open Claude Code at the repository root and run one phase at a time:

```text
/speckit-implement Phase 1 (Setup) only: T001–T010
```

Then, after reviewing and committing:

```text
/speckit-implement Phase 2 (Foundational): T011–T032
/speckit-implement Phase 3 (US1): T033–T044
/speckit-implement Phase 4 (US2): T045–T053
/speckit-implement Phase 5 (US3): T054–T067
/speckit-implement Phase 6 (US4): T068–T072
/speckit-implement Phase 7 (Polish): T073–T081
```

- `/speckit-implement` reads `tasks.md`, writes the tests first, implements, and marks each task
  `[x]` in `tasks.md` as it finishes. The text after the command limits it to the tasks you name.
- US1 and US2 are independent: two people can take one each after Phase 2. US3 needs both, and
  US4 needs US3.
- At the end of each phase, check its **Checkpoint** in `tasks.md` and run the matching scenarios
  in [`quickstart.md`](specs/001-frontend-integration-api/quickstart.md) (S1, S2, …).
- Commit after each phase with Conventional Commits, for example
  `feat(intake): public registration endpoint (US1)`.
- If code and tasks drift (a task was skipped or done differently), run `/speckit-converge`: it
  compares the code with the spec and appends the missing work to `tasks.md`. Run
  `/speckit-analyze` again whenever you edit the spec, plan or tasks.

### 3B. Run the tasks with any AI assistant (plain prompt)

Open the repository in your assistant's agent mode, on branch `001-frontend-integration-api`.
Copy the prompt below, replace the phase line with the phase you're doing, and send it. Do one
phase per conversation, review and commit, then start a new conversation for the next phase. The
phase table, independence of US1/US2, checkpoints and commit advice from 3A all apply.

````text
You are implementing feature 001 (Frontend Integration API) of a Django 5.2 + DRF backend. The
task list in specs/001-frontend-integration-api/tasks.md is the plan you must execute.

PHASE TO IMPLEMENT NOW: Phase 1 (Setup), tasks T001–T010
(other phases: Phase 2 Foundational T011–T032, Phase 3 US1 T033–T044, Phase 4 US2 T045–T053,
Phase 5 US3 T054–T067, Phase 6 US4 T068–T072, Phase 7 Polish T073–T081)

Before writing any code, read these files completely:
1. .specify/memory/constitution.md           (non-negotiable rules)
2. CLAUDE.md                                  (conventions: services/selectors, Spanish messages, etc.)
3. specs/001-frontend-integration-api/spec.md
4. specs/001-frontend-integration-api/plan.md (stack and source tree)
5. specs/001-frontend-integration-api/research.md (decisions R1–R19, referenced by the tasks)
6. specs/001-frontend-integration-api/data-model.md
7. specs/001-frontend-integration-api/contracts/openapi.yaml (the API contract)
8. specs/001-frontend-integration-api/quickstart.md (how to run and verify)
9. specs/001-frontend-integration-api/tasks.md

Then, for the phase above only:
- Work through the tasks in ID order. Tasks marked [P] are independent of each other, but you may
  still do them one by one.
- Skip tasks already marked [x]. If an earlier phase has unchecked tasks, stop and tell me.
- Tests first: write the test tasks of the phase, run them, and confirm they fail before writing
  the implementation. Then implement until they pass.
- After finishing each task, change its "- [ ]" to "- [x]" in tasks.md.
- Follow the task text exactly: file paths, field names, limits, Spanish messages and error codes
  are quoted on purpose. Do not rename fields, codes or URLs.
- Never change contracts/openapi.yaml, spec.md or the constitution. If a task contradicts them,
  or something is ambiguous, stop and ask me instead of guessing.
- Business rules go in services.py and reads in selectors.py. Stage changes only through
  leads.services.change_stage(). No logic in model save() or signals.
- Tests run on PostgreSQL through Docker Compose (never SQLite). Never log names, emails, phones
  or note text. Never commit .env or secrets.
- Use only the dependencies listed in plan.md / research.md R2. Ask before adding any other.

When the phase is done:
- Run the quality gates from quickstart.md §2 (ruff check, ruff format --check, pytest --cov,
  makemigrations --check, spectacular --validate) and fix failures.
- Check the phase's "Checkpoint" line in tasks.md and run the matching quickstart scenarios.
- Report: tasks completed, files created or changed, test results and coverage, anything skipped
  or that needs my decision. Suggest a Conventional Commit message. Do not commit or push yourself.
````

Without any assistant, work through `tasks.md` by hand in the same order and tick each checkbox.

### 4. Rules that are easy to miss

- Business rules go in `services.py`, reads in `selectors.py`. Stage changes only through
  `leads.services.change_stage()`.
- Tests run against PostgreSQL (Docker), never SQLite. Coverage ≥ 80% on `apps/`.
- Never log names, emails, phones or note text.
- Never commit `.env` or secrets. Copy `.env.example`.

## Getting started

You need Docker + Docker Compose. [uv](https://docs.astral.sh/uv/) and Python 3.12 are only
needed to run outside Docker.

```bash
# Setup and run (web :8000, db postgres:16, mailpit :8025)
cp .env.example .env                 # local-only values, never commit .env
docker compose up --build -d
docker compose exec web python manage.py seed_demo_data      # demo users and ~60 leads
docker compose exec web python manage.py createsuperuser     # for /gestion/
docker compose restart web           # after pulling or editing code: gunicorn does not reload

# Quality gates (same as CI)
docker compose exec web uv run ruff check .
docker compose exec web uv run ruff format --check .
docker compose exec web uv run pytest --cov=apps
docker compose exec web uv run coverage report --fail-under=80   --include="apps/*" --omit="*/migrations/*,*/tests/*"
docker compose exec web uv run python manage.py makemigrations --check --dry-run
docker compose exec web uv run python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yaml
docker compose exec -e DJANGO_SETTINGS_MODULE=config.settings.production   -e DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"   web uv run python manage.py check --deploy
```

- API docs (Swagger UI): http://localhost:8000/api/docs/. Admin: http://localhost:8000/gestion/.
  Mailpit: http://localhost:8025.
- Demo sign-in: `personal@posgrado.demo` or `director@posgrado.demo`, with the
  `DEMO_USER_PASSWORD` from your `.env`.
- Tests run against PostgreSQL in Docker, never SQLite.
- The frontend points `NEXT_PUBLIC_API_URL` at `http://localhost:8000`, and Turnstile uses the
  Cloudflare test keys locally.

The API scenarios (S1–S5), the end-to-end check with the frontend and the latest validation
log are in
[`specs/001-frontend-integration-api/quickstart.md`](specs/001-frontend-integration-api/quickstart.md).

## Team: Group 9

Course: Tendencias de Arquitectura de Software, Unidad de Posgrado FISI, UNMSM.

- Ayala Alberca, Sebastián
- Ayala Salvatierra, Freddy
- Gamarra Chavez, Diego
- Jara Espinoza, Ángela
- Reyes Fabian, Zamir
