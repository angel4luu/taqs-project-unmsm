# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this repo is

The **backend** of an admissions CRM for the Unidad de Posgrado (UPG), Facultad de Ingeniería
de Sistemas e Informática (FISI), UNMSM. It provides:

- a public, anonymous REST API (`/api/v1/`) used by the **public registration site**, and an
  authenticated **staff REST API** (JWT) used by the **staff portal** (`/portal/`). Both UIs live
  in a separate frontend repository (Next.js, deployed on Vercel at
  `posgrado-fisi-crm.vercel.app`) (ADR-0009, ADR-0010)
- the **Django admin** (`/gestion/`), only for superusers (users, import, anonymization) and the
  Director's catalog management. Do not build Kanban or report pages in the admin.

Do not build public pages here.

MVP: **Admisión y seguimiento de interesados**. It centralizes prospects coming from social
media, web forms and WhatsApp, tracks each one through the admission funnel, logs follow-up
notes, records why prospects do not convert, and gives the Director reports.

Background (Spanish slides, image-only PDF): `docs/source/g9-analisis-estrategico-posgrado-fisi.pdf`.
Key facts from it:

- Current process: ads on Facebook/Instagram/LinkedIn/TikTok (paid Meta ads) → everything goes
  to one WhatsApp number answered by one person → brochure sent → data kept by hand in Excel.
- About 1,000 prospects and 250 applicants (25%) per semester. The admission cycle lasts 4 months
  and has three stages: Inscripción → Examen → Entrevista. Drop-out reasons are not recorded.
- There is no DBMS and no access to the FISI datacenter, and data only goes back to 2025. A
  chatbot exists but is not in use.
- Target flow: single form → CRM → follow-up by state → application.

## Source of truth

1. `.specify/memory/constitution.md`: non-negotiable principles. Read it before planning or
   implementing anything.
2. `docs/architecture/`: the shared architecture baseline. Every `/speckit-plan` MUST follow it.
   - `overview.md`: context, C4 diagrams, app layout and dependency rules, deployment,
     cross-cutting concerns, open questions
   - `domain-model.md`: glossary, entities, funnel state machine, follow-up rules, roles,
     indicators, deduplication
   - `api-guidelines.md`: versioning, naming, pagination, error envelope, security
   - `roadmap.md`: ordered Spec Kit features 001–005 across the 3 sprints
3. `docs/adr/`: architecture decisions. `Accepted` ADRs are binding; deviating from one needs a
   new ADR.
4. `specs/NNN-feature/`: the spec, plan, tasks and contracts of the feature in progress.
5. This file: day-to-day conventions.

## Spec Kit workflow

Features are developed with Spec Kit skills, in order:

`/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` →
`/speckit-analyze` → `/speckit-implement` (and `/speckit-converge` to close gaps).

- Feature numbering is sequential (`001-…`, `002-…`); each feature gets its own branch.
- Do not write application code outside a feature that has an approved `tasks.md`.

## Stack

- Python 3.12, Django 5.2 LTS, Django REST Framework, drf-spectacular (OpenAPI), PostgreSQL 16.
- pytest + pytest-django + factory_boy, uv, ruff.
- Staff API auth: JWT (simplejwt), one 8-hour access token with no refresh (demo-data MVP), sent
  in the `Authorization` header. Admin: Django sessions. Public API: anonymous, protected by
  Cloudflare Turnstile and DRF throttling (database cache).
- Email through Django's email backend, behind the `notifications` adapter. Free demo staging
  selects the Gmail API backend over HTTPS with `EMAIL_BACKEND`; local development uses Mailpit.
  The staging scheduler runs manually from a team machine. **No Celery or Redis.**
- Docker Compose for local development (`web`, `db`, `mailpit`); the frontend team uses it too.
  Turnstile uses test keys locally.
- The MVP ends with **one free Render staging deployment** (Docker web service + free Render
  Postgres 16, `render.yaml`, region `virginia`) that holds **demo data only**. There is no cron
  job on staging; run `run_scheduled_jobs` from a team machine using the database's external URL
  (ADR-0014, Proposed). There is no production environment in the MVP (ADR-0011).
- GitHub Actions runs CI on every PR. Render auto-deploys `main` after checks pass (set up in
  feature 005).
- **The API contract is the frontend's existing client** (`src/lib/services/mapeo.ts` and
  `repositorio.ts` in `SebastianAyala201/posgrado-fisi-crm`). Match its field names and lowercase
  codes. The frontend's only required change is the Turnstile widget.
- Settings come from environment variables. Never commit secrets or `.env`.

## Domain glossary (Spanish term → code name)

The full version is in `docs/architecture/domain-model.md`.

| Spanish | Code | Meaning |
|---|---|---|
| Interesado | `Prospect` | A person (deduplicated by normalized email/phone) |
| Interés / oportunidad | `Lead` | A prospect's interest in one program in one cycle. **The funnel stage lives here.** |
| Postulante | derived | A lead that reached `ENROLLED` or a later stage |
| Canal de captación | `Channel` (TextChoices) | FACEBOOK, INSTAGRAM, LINKEDIN, TIKTOK, WHATSAPP, WEB, REFERRAL (values `facebook` … `referral`) |
| Programa / Proceso de admisión | `Program` / `AdmissionCycle` | Catalogs |
| Etapa | `Stage` | NEW → CONTACTED → FOLLOW_UP → ENROLLED → EXAM → INTERVIEW → ADMITTED, plus LOST |
| Cambio de etapa | `StageTransition` | Append-only history |
| Nota de seguimiento | `FollowUpNote` | Append-only follow-up log |
| Motivo de no conversión | `LossReason` (TextChoices) | Required when moving a lead to LOST |
| Consentimiento | `Prospect.consent_at`, `consent_text_version`, `promo_opt_in` | Required to store a prospect |
| Director de Posgrado / Personal UPG | Groups `Director` / `Personal UPG` | Staff roles (`director` / `personal` in the API) |

The frontend uses Spanish names internally (`nombres`, `etapa: "nuevo"`…) and translates them
itself to the API's English snake_case fields and lowercase codes (`stage: "follow_up"`). The
exact contract is in `specs/001-frontend-integration-api/frontend-alignment.md` §3.

## Conventions

- Code, identifiers, commits and technical docs are in **English**. Text users see (API error
  messages, validation messages, choice labels) is in **Spanish (es-PE)**.
- REST endpoints go under `/api/v1/`. Keep the OpenAPI schema accurate, since it is the contract
  with the frontend.
- Apps live in `apps/`, and the project config in `config/settings/{base,local,test,production}.py`.
  Respect the app dependency rules in `overview.md` §6.
- Writes and business rules go in `services.py`, and read queries in `selectors.py`. Views,
  serializers, admin forms and actions, and commands only call these, never in `save()` or
  signals. Stage changes always go through `leads.services.change_stage()`.
- Public DRF views declare `AllowAny` explicitly, because the default permission is
  `core.permissions.IsStaffRole` (authenticated and in the `Director` or `Personal UPG` group;
  deny by default, spec 001 FR-013).
- History and audit tables are append-only.
- Never log personal data (names, emails, phones, DNI).
- Write tests first for domain rules. Tests run against PostgreSQL.
- Commits follow Conventional Commits.

## Commands

Staging one-off commands (`createsuperuser`, demo seeds, training and scheduler) use the
database's **external** URL from a team machine. Follow
[the staging runbook](docs/operations/staging-runbook.md#commands-from-a-team-machine); never
put staging secrets in this repository.

```bash
# Setup and run (web :8000, db postgres:16, mailpit :8025)
cp .env.example .env                 # local-only values, never commit .env
docker compose up --build -d
docker compose exec web python manage.py seed_demo_data      # demo users and ~60 leads
docker compose exec web python manage.py seed_demo_history   # 3 synthetic past cycles (demo only)
docker compose exec web python manage.py run_scheduled_jobs --dry-run  # preview counts only
docker compose exec web python manage.py run_scheduled_jobs --digest-now  # run today's digest
docker compose exec web python manage.py train_model         # train + publish (--dry-run to preview)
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

- Swagger UI: http://localhost:8000/api/docs/. Health: `/health/live`, `/health/ready`.
- Tests always run on the Compose PostgreSQL (`--ds=config.settings.test` is forced in
  `pyproject.toml`). One file: `docker compose exec web uv run pytest path/to/test_x.py`.
- `@pytest.mark.slow` marks wall-clock budget tests. They only warn when `CI` is set.
- API scenarios S1–S5 and the end-to-end check with the frontend: `specs/001-frontend-integration-api/quickstart.md`.
