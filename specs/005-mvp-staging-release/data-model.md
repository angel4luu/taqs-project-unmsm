# Data Model: MVP Staging Release (005)

**No database changes.** This feature adds no models, fields or migrations. Staging runs the
schema of features 001, 002, 003 and 006 as merged on `main`.

## Configuration entities

| Entity | Where | Defined in |
|---|---|---|
| Staging environment (web service, database, environment group; no cron job) | `render.yaml` | [contracts/render-blueprint.md](contracts/render-blueprint.md) |
| Environment variables | `crm-stg-shared` group; secrets in the Render dashboard | same |
| `DEMO_ENVIRONMENT` setting | `config/settings/base.py` (env bool, default `False`) | [contracts/deploy-checks.md](contracts/deploy-checks.md) |
| Deployment checks `core.W001`–`core.W010` | `apps/core/checks.py` | same |
| Gmail API email backend and its three credentials | `apps/notifications/backends.py`; secrets in the Render dashboard | [contracts/gmail-api-backend.md](contracts/gmail-api-backend.md) |

## Demo data set (existing commands, run on staging)

| Data | Command | Notes |
|---|---|---|
| Superuser for `/gestion/` | `createsuperuser` | one per team member who needs the admin; deactivated after the course |
| Demo users (`director@…`, `personal@…`) and ~60 leads | `seed_demo_data` | password from `DEMO_USER_PASSWORD`; `@example.com` prospect emails (never emailed) |
| Three synthetic past cycles | `seed_demo_history` | training data for 002 |
| Published model | `train_model` | stored in `ia.ModelVersion` (database), so the web service sees it at once |
| Personal staff accounts (optional) | admin, by a superuser | institutional email, added to `EMAIL_ALLOWED_RECIPIENTS`; group "Personal UPG" or "Director" |

Real prospect data is never loaded (constitution, Environments).

## Documents (versioned in the repo)

| Document | Fields |
|---|---|
| Security checklist result (`docs/operations/security-checklist.md`) | date, commit SHA, who ran it, per check: result, evidence, accepted exception (reason, risk, who accepted) |
| Smoke test result (in the runbook's validation log) | date, commit, count, 2xx/4xx/5xx, p50/p95/max, PASS/FAIL |
| End-to-end result (`quickstart.md` validation log) | date, commit, frontend URL, each step's outcome, findings |
| Training record (`docs/manuals/registro-capacitacion.md`) | fecha, asistentes (nombre y rol), temas, tareas completadas sin ayuda, preguntas y pedidos de cambio |
| Database expiry (runbook) | creation date, expiry date, grace end, decision (recreate or upgrade) |
