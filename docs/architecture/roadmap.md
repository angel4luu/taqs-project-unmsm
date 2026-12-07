# Roadmap: Spec Kit Features

Status: **Baseline v1.1**, dated 2026-11-02 and **re-sliced 2026-11-30** after reviewing the final
frontend repo ([ADR-0009](../adr/0009-frontend-staff-portal.md),
[ADR-0010](../adr/0010-staff-api-jwt.md), [ADR-0011](../adr/0011-hosting-render.md),
[frontend-alignment.md](../../specs/001-frontend-integration-api/frontend-alignment.md)).

The frontend team built the public site, the staff portal and the client for this API. Backend
work is organized around the contract that client already speaks. The frontend's README plans
week 14 for backend integration and week 15 for IA, ML and Data. Each feature goes through
`/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` →
`/speckit-analyze` → `/speckit-implement`.

During the sprints everything runs **locally with Docker Compose**, and the frontend runs in API
mode against it. The only hosted environment is **Render staging with demo data at the end of the
MVP**. Production is out of MVP scope.

---

## 001-frontend-integration-api (Sprints 1–2)

Spec: [`specs/001-frontend-integration-api/spec.md`](../../specs/001-frontend-integration-api/spec.md).
Delivered in reviewable increments.

| Increment | Sprint | Content | Done when |
|---|---|---|---|
| Foundational phase | 1 | Project layout, settings, Docker Compose (`web`, `db`, `mailpit`), `seed_demo_data`, uv/ruff/pytest, error envelope, request ID, JSON logs, health checks, OpenAPI + Swagger, CI. Users and groups, catalogs (7 programs with the frontend's codes), Django admin at `/gestion/` | `docker compose up` serves `/health/ready` and Swagger in < 15 min. CI green |
| US1 Public registration (P1) | 1 | Registration in the frontend's format, consent stamped by the server, Turnstile, throttling, dedup, random lead id | The frontend form (with the Turnstile widget) registers against local, and duplicates and bots are handled |
| US2 Staff access (P1) | 1 | JWT login (8 h), roles, login throttling, CORS for Vercel | The portal logs in as `personal` and `director` against local |
| US3 Funnel (P2) | 2 | `GET /leads/` (full cycle with notes and transitions), `change_stage` with loss reasons and corrections, quick-add through the staff token | A WhatsApp prospect is added and moved to admitted or lost on the portal Kanban, with complete history |
| US4 Notes and follow-up (P2) | 2 | Notes (append-only), first-contact rule, `follow_up_at` | Notes and follow-ups show in the portal, and response time is computed |

## 002-ia-analytics (Sprint 3, week 15)

- `ia` app:
  - feature extraction matching the frontend's `modelo.ts` (channel, program, contact method,
    message, promo opt-in, log hours to first response, contacts in the first 14 days)
  - `train_model` command: scikit-learn logistic regression, compared with Random Forest and a
    baseline, published as a model version only if it beats the baseline
  - `GET /ia/predictions/` and `GET /ia/model/`
- `reporting`: `GET /reports/overview/` (per-cycle history and projection). These are the tested,
  server-side indicators.
- Training data: three synthetic past cycles stored as demo leads (`seed_demo_history`),
  calibrated on UPG figures, until the Excel import (004) provides 2025 data (then retrain).
  004 can reuse `leads.services.insert_historical_leads` to load history with its real dates.
- The public chat assistant moved to **006** (split 2026-11-30). Spec:
  [`specs/002-ia-analytics/`](../../specs/002-ia-analytics/spec.md).
- New dependencies: scikit-learn (and numpy), justified in its plan.
- **Done when:** the "IA y Analítica" page and the probability column work against the API.

## 003-notifications (Sprint 2–3)

- **Status:** implemented locally and merged; staging integration belongs to 005.
- Email adapter, `Lead.confirmation_sent_at`, and the **confirmation email** to web registrants
  (on_commit, with retry).
- **Daily reminder digest**: unattended leads (> 48 h in `new`), stale leads, and follow-ups due
  or overdue.
- `run_scheduled_jobs` command for retry and once-daily digests. On free staging it is run
  manually from a team machine; there is no cron job (ADR-0014, Proposed).
- For 005: configure `EMAIL_BACKEND=apps.notifications.backends.GmailAPIBackend` and a non-empty
  `EMAIL_ALLOWED_RECIPIENTS` before enabling demo email delivery.
- **Done when:** a local registration delivers a confirmation email to Mailpit, and running the
  scheduler command by hand sends the right digest once per day.

## 004-excel-import (Sprint 3)

- `import_leads_xlsx` management command: column mapping, `--dry-run`, idempotent upserts, and an
  error report. Requires a sample file (open question OQ-5). Feeds the model training in 002.
- **Done when:** a sample of the 2025 Excel file loads locally, with a reconciliation report. Real
  personal data never goes to staging; use an anonymized sample there.

## 005-mvp-staging-release (Sprint 3)

- **Status:** local implementation underway; deploy rehearsal, browser checks, training and
  tear-down remain manual.
- **Deploy rehearsal:** free Render web service, free Postgres 16 and an environment group in
  `virginia`, declared in `render.yaml`; auto-deploy after checks pass. There is **no cron job**
  on staging. Run scheduler commands manually against the database's external URL from a team
  machine ([runbook](../operations/staging-runbook.md)).
- Gmail API backend over HTTPS through `EMAIL_BACKEND`, with approved recipient allow-list.
- Vercel production and scoped preview origins in CORS; Turnstile on the production hostname. Frontend
  `NEXT_PUBLIC_API_URL`.
- An "Entorno de demostración" banner in the admin, and demo data loaded with `seed_demo_data`.
  Plan the free Postgres's 30-day expiry and reseed if needed.
- End-to-end test of the full flow on staging with the frontend in API mode, a security
  checklist (`check --deploy`, headers, CORS, token lifetime), and a load smoke test of the
  registration endpoint on a warm service.
- Runbook in `docs/operations/`. Staff portal manual and Director guide in `docs/manuals/`
  (with the frontend team).
- **Done when:** the full flow (public form → portal Kanban → IA y Analítica) is demoed on Render
  staging, and UPG staff have been trained on it.

## 006-admission-assistant (Sprint 3, after its ADR)

- Public `POST /ia/chat/` used by the landing page's chat widget: a language model answers from
  public UPG information only, with the frequent-question rules as fallback.
- Needs a **constitution amendment** (public endpoints beyond registration) and an **ADR** for the
  language model: provider, cost cap, abuse limits, Ley 29733 (transfer abroad of what visitors
  type), notice to visitors.
- Independent of lead data; only reads the program catalog.
- **Done when:** the landing page assistant answers through the API, throttled, with nothing
  logged or stored.

---

## Deferred after the MVP (explicitly out of scope)

- **Production environment** for real use: PITR backups, real email domain, alerting, a
  retention process, and consent text approved by the Director
- Refresh tokens or HttpOnly-cookie sessions, and server-enforced export permissions
  (production hardening)
- WhatsApp Business API / chatbot intake
- Meta Lead Ads webhook
- Prospect merge tool, two-factor authentication for the admin
- Grade-process tracking (*trámites de grados*) and academic management reports, which were
  priorities 2 and 3 of the diagnosis

## Dependencies and parallel work

```mermaid
flowchart LR
    f001[001 frontend integration API] --> f002[002 ia & analytics]
    f001 --> f003[003 notifications]
    f001 --> f004[004 excel import]
    f004 -. "real 2025 data (optional)" .-> f002
    f002 --> f005[005 MVP staging release]
    f003 --> f005
    f004 --> f005
    f001 -. "catalog only" .-> f006[006 admission assistant]
    f006 --> f005
```

- Within 001, US1 and US2 can run in parallel after the foundational phase. US3 and US4 share the
  `leads` app, so plan them as one sprint.
- 003's email adapter can be built in parallel with 001's US3 and US4.
- 002 can start on synthetic data before 004 lands.
- 006 is independent of 001's lead work, but waits for its ADR and the constitution amendment.
- The frontend's only required change (the Turnstile widget) should land in Sprint 1, together
  with US1.
