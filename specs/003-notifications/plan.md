# Implementation Plan: Email Notifications

**Branch**: `003-notifications` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-notifications/spec.md` (clarified 2026-12-07:
digest to "Personal UPG" only; staging delivery limited by an allow-list).

**Base**: `main` at `18fb9fa` (001, 002 and 006 merged).

## Summary

A new `apps/notifications` app sends two emails through one adapter on Django's email backend
(ADR-0005). The **confirmation** goes to web registrants: `register_lead()` sends a `lead_registered`
signal, the `notifications` receiver schedules `send_confirmation` with `transaction.on_commit`,
and the send runs synchronously with a 5-second timeout, under a row lock, setting
`Lead.confirmation_sent_at` once. `Lead.confirmation_requested_at` tracks the latest unsent web
registration for retry eligibility, including re-registrations. The **daily digest** goes to
"Personal UPG": open leads that are
unattended (> 48 h in `new`), due or overdue for follow-up, or inactive (> 3 days), one section per
rule, at most once per recipient per Lima day thanks to a small `DigestDelivery` table. One command,
`run_scheduled_jobs`, retries failed confirmations on every run and sends the digest when due, for
the single Render cron job (ADR-0011, wired in 005). An allow-list setting keeps staging from
emailing anyone but the team. `seed_demo_data` gains realistic past dates so the digest (and the
002 page) have something to show.

## Technical Context

**Language/Version**: Python 3.12, Django 5.2 LTS

**Primary Dependencies**: Django REST Framework, drf-spectacular, django-environ (existing). **No new
dependency**: Django's email framework and templates.

**Storage**: PostgreSQL 16. New table `notifications_digestdelivery`; new nullable
`Lead.confirmation_requested_at` and existing `Lead.confirmation_sent_at`
([data-model.md](data-model.md)).

**Testing**: pytest + pytest-django + factory_boy on PostgreSQL; Django's locmem email backend; a
test backend that raises to simulate outages; services take an explicit `now` so time rules are
tested without a clock library; `captureOnCommitCallbacks` for the on-commit path.

**Target Platform**: Linux container (Docker Compose with Mailpit locally; Render staging, demo data
only, provider chosen in 005).

**Project Type**: Web service (modular Django monolith); this feature adds no HTTP endpoint.

**Performance Goals**: registration response unchanged when email is down, beyond the 5-second email
timeout (FR-004, SC-005); a scheduler run with 1,000 open leads under 10 s.

**Constraints**: no Celery, Redis or broker (ADR-0005); `leads` must not import `notifications`
(overview §6); no personal data in logs (constitution IV); at most one recorded confirmation per
lead and one digest per recipient per day under overlapping runs (SC-004). SMTP acceptance and
database commit are not atomic, so a process crash in that interval can duplicate either email.

**Scale/Scope**: under 20 confirmations a day, 1–3 digest recipients, about 1,000 open leads per
cycle.

No NEEDS CLARIFICATION items remain; design points are settled in [research.md](research.md)
R1–R13.

## Constitution Check

*GATE: checked before research and after Phase 1 design. Constitution v1.2.0.*

| Rule | Design response | Status |
|---|---|---|
| I. API-first; OpenAPI is the contract | No endpoint added or changed; the registration response is identical with or without email (FR-004). The OpenAPI schema is unchanged. | Pass |
| I. Shared services; admin limited | Sending, retrying and digest selection are `notifications` services and selectors, called by the signal receiver and the command. Admin shows `DigestDelivery` read-only to superusers at most. | Pass |
| II. Traceability, append-only history | `register_lead()` writes only `Lead.confirmation_requested_at` for an unsent web confirmation; the notifications service writes only `Lead.confirmation_sent_at` on successful handling. The demo backdating service moves timestamps only on leads created in the same seed run (< 1 hour old, `DEMO_DATA_ALLOWED`), as 002 did for historical inserts ([R13](research.md#r13-demo-data-for-the-digest-and-the-002-page)). | Pass |
| III. Test-first for domain rules; PostgreSQL; ≥ 80 % | Tests first for: who gets a confirmation, once-only under concurrency, retry window, digest sections and priority, recipients, once-per-day, missed days, allow-list, undeliverable domains, log privacy. No endpoint, so no new contract test; the registration contract tests stay green. | Pass |
| IV. Personal data and least privilege | Logs carry lead public IDs, user IDs, template names and error classes only ([R12](research.md#r12-logging-without-personal-data)); a test scans a full run's logs. Staff digests contain names, which both staff roles may see. Allow-list on staging stops mail to strangers. Secrets (provider credentials) via `EMAIL_URL` env. | Pass |
| IV. Public endpoints | None added. | Pass |
| V. MVP simplicity | No dependency, no broker, no datastore; one small table justified in R10. | Pass |
| Stack: background work via management commands from a Render cron job | `run_scheduled_jobs`, one cron entry (005). | Pass |
| Environments: demo data only on staging | Demo seed changes gated by `DEMO_DATA_ALLOWED`; staging email limited by the allow-list. | Pass |
| Architecture baseline | `notifications → leads, accounts (via leads' User FK), catalog (read through leads), core`; `leads` sends a signal and never imports `notifications` (overview §6). ADR-0005: adapter, synchronous send with timeout, no email log table (`DigestDelivery` stores no email, only a per-day delivery marker; R10). ADR-0011: single cron job. | Pass |
| Quality gates | ruff, format, pytest + coverage, migrations check, `spectacular --validate --fail-on-warn`, `check --deploy`. | Pass |

**Post-design re-check (after Phase 1)**: Pass. One deviation from the overview's dependency diagram
needs a note: `notifications` reads `accounts.User` (digest recipients) and the group name constant
from `accounts.services`. The diagram lists only `notifications → leads, core`, but `leads → accounts`
already exists and the recipient query is a read of the staff users; the plan adds the
`notifications → accounts` edge to overview §6 in this feature's docs task rather than a new ADR, as
it changes no decision. No Accepted ADR is contradicted.

## Project Structure

### Documentation (this feature)

```text
specs/003-notifications/
├── spec.md
├── plan.md                        # this file
├── research.md                    # R1–R13
├── data-model.md
├── quickstart.md                  # Q1–Q6
├── contracts/
│   ├── run_scheduled_jobs.md      # command interface
│   └── emails.md                  # email content
├── checklists/requirements.md
└── tasks.md                       # /speckit-tasks
```

### Source Code (repository root)

```text
apps/
  notifications/                   # new app (label `notifications`)
    apps.py                        # ready(): connect the lead_registered receiver
    models.py                      # DigestDelivery
    email.py                       # send_email(template, to, context, *, ref) → SENT | CAPTURED | UNDELIVERABLE; allow-list, undeliverable domains
    services.py                    # send_confirmation(lead_id, source, now), retry_confirmations(now, dry_run), send_digests(now, force, dry_run)
    selectors.py                   # confirmation_candidates(now), digest_leads(now), digest_recipients(leads)
    receivers.py                   # on lead_registered → guarded on_commit(send_confirmation)
    admin.py                       # read-only DigestDelivery (superusers)
    templates/notifications/
      confirmation/subject.txt, body.txt, body.html
      digest/subject.txt, body.txt, body.html
    management/commands/run_scheduled_jobs.py   # --dry-run, --digest-now
    migrations/0001_initial.py
    tests/
      test_email.py, test_confirmation.py, test_retry.py, test_digest_selection.py,
      test_digest_recipients.py, test_digest_delivery.py, test_command.py, test_privacy.py,
      test_templates.py
  leads/
    signals.py                     # lead_registered
    models.py                      # + confirmation_requested_at
    migrations/0003_lead_confirmation_requested_at.py
    services.py                    # register_lead records request time and sends signal; + backdate_lead (demo only)
    management/commands/seed_demo_data.py   # spread leads over the past 3 weeks (R13)
    tests/test_signals.py, test_backdate_lead.py, test_seed_demo_data.py (updated)
config/
  settings/base.py                 # + apps.notifications; EMAIL_URL default consolemail://; notification and digest settings
  settings/local.py                # unchanged (Mailpit)
.env.example                       # + email, allow-list, contact and digest settings
docs/architecture/overview.md      # §6: notifications → accounts edge; §7.3 option names
docs/architecture/roadmap.md       # 003 status
CLAUDE.md                          # run_scheduled_jobs command
```

**Structure Decision**: The existing modular monolith, with the `notifications` app the overview
already reserves. Lead registration and request-time writes stay in `leads` (`register_lead`
signals; `backdate_lead` for demo data). `notifications` only reads leads, except setting
`confirmation_sent_at` through a field-limited update, which domain-model §6 assigns to the
confirmation step.

## Phase outline for `/speckit-tasks`

1. **Setup**: `notifications` app skeleton and registration; settings and `.env.example`;
   `EMAIL_URL` default in base.
2. **Foundational**: email adapter with allow-list and undeliverable domains (test-first);
   `lead_registered` signal in `leads`; `DigestDelivery` model and migration; templates scaffold.
3. **US1 (P1) Confirmation**: `send_confirmation` (who, once-only, lock, capture), receiver and
   on-commit wiring, retry selector and service, templates, failure logging; registration tests stay
   green.
4. **US2 (P1) Digest**: `digest_leads` sections and priority, recipients, `send_digests` with
   once-per-day and per-recipient retry, due window, templates.
5. **US3 (P2) Command**: `run_scheduled_jobs` with `--dry-run`, `--digest-now`, counts, exit
   status, both parts always run; log privacy test over a full run.
6. **Demo data**: `backdate_lead` (test-first) and `seed_demo_data` spreading (R13); existing seed
   tests updated.
7. **Polish**: overview §6/§7.3, roadmap, CLAUDE.md; quickstart Q1–Q6; full gates.

## Complexity Tracking

| Item | Why needed | Simpler alternative rejected because |
|---|---|---|
| `DigestDelivery` table (ADR-0005 says "no email log table") | Once per recipient per day with a per-recipient retry (FR-011) needs state; the row holds only a user ID and a date | One row per day cannot retry a single recipient; no state at all sends duplicates on every 15-minute run |
| Backdating demo leads' timestamps (R13) | The digest's done-when check and the 002 page need leads of different ages | Rebuilding the seed on `insert_historical_leads` loses the staff actor on history; factories only cannot demo the digest |
