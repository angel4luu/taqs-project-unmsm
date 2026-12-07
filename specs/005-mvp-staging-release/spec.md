# Feature Specification: MVP Staging Release

**Feature Branch**: `005-mvp-staging-release`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "005-mvp-staging-release: per roadmap.md §005 and ADR-0011. One Render staging environment (region virginia) declared in render.yaml: Docker web service crm-backend-stg (free plan, migrate on start, health check /health/ready), Render Postgres 16 crm-stg, one cron job crm-scheduler every 15 min running run_scheduled_jobs, environment group, secrets sync:false. Demo data only (seed_demo_data, seed_demo_history, train_model), plan for the free Postgres 30-day expiry. Auto-deploy main after CI passes. CORS for the Vercel production and preview origins, Turnstile hostnames, frontend NEXT_PUBLIC_API_URL. "Entorno de demostración" banner in the admin. Real email delivery on staging only through an allow-list (EMAIL_ALLOWED_RECIPIENTS) with a provider EMAIL_URL. Security checklist (check --deploy, headers, CORS, token lifetime), load smoke test of registration on a warm service, end-to-end test of the full flow with the frontend in API mode. Runbook in docs/operations/, staff portal manual and Director guide in docs/manuals/. Done when the full flow (public form → portal Kanban → IA y Analítica) is demoed on Render staging and UPG staff have been trained."

## Context

Features 001, 002, 003 and 006 run locally with Docker Compose and pass their quickstarts against
the frontend in API mode. Nothing is hosted yet. This feature delivers the MVP's **only hosted
environment**: a staging environment with **demo data only** (constitution, Environments;
ADR-0011), reachable by the deployed frontend, so the Director and UPG staff can use the full
flow and be trained on it. Production and real prospect data are out of scope.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The team publishes the backend to staging from the main branch (Priority: P1)

A team member merges a reviewed pull request into the main branch. After the automated checks
pass on that commit, the staging backend updates itself: the new version is built, pending
database changes are applied, and the service only takes traffic once its readiness check
passes. The whole environment (web service, database, scheduled job, shared settings) is
described in one versioned file in the repository, so anyone on the team (or FISI TI later) can
recreate it. Secrets are entered once in the hosting dashboard and never stored in the
repository.

**Why this priority**: Every other story needs a running environment. The roadmap asks for a
deploy rehearsal on day 1 of the sprint to surface platform problems early.

**Independent Test**: From an empty hosting workspace, create the environment from the
repository's environment file, enter the secrets, and confirm the readiness check answers and
the API documentation loads over HTTPS. Then merge a trivial change and confirm it is live
without manual steps, and that a commit whose checks fail is not deployed.

**Acceptance Scenarios**:

1. **Given** an empty workspace and the repository, **When** a team member creates the
   environment from the environment file and enters the documented secrets, **Then** the web
   service, database and scheduled job are created in the same region and the readiness check
   reports healthy.
2. **Given** a running staging environment, **When** a pull request is merged and its checks
   pass on the main branch, **Then** the new version is live within 15 minutes with no manual
   step, and database migrations have been applied before it serves traffic.
3. **Given** a commit on the main branch whose checks fail, **When** the hosting platform
   evaluates it, **Then** it is not deployed and the previous version keeps serving.
4. **Given** the repository, **When** anyone searches its files and history for secrets,
   **Then** none are found; every secret is declared as "set in the dashboard" in the
   environment file.
5. **Given** a version whose start-up fails (for example a failing migration), **When** it is
   deployed, **Then** the previous version keeps serving and the failure is visible in the
   platform logs.

---

### User Story 2 - Prospects and staff use the deployed frontend against staging (Priority: P1)

A visitor opens the deployed public site, fills in the registration form (with the bot check),
and gets the confirmation screen. A UPG staff member signs in to the deployed staff portal, sees
the new prospect on the Kanban board, moves it through the funnel and adds a note. The Director
signs in and opens "IA y Analítica" with its indicators and predictions. All of this uses the
staging backend, with demo data loaded beforehand.

**Why this priority**: This is the feature's "done when": the full flow demoed on staging.

**Independent Test**: With the deployed frontend pointing at staging, walk the full flow
(public form → portal Kanban → IA y Analítica) in a browser, as in feature 001's quickstart, and
confirm each step works without errors in the browser console.

**Acceptance Scenarios**:

1. **Given** staging with demo data and the deployed frontend pointing at it, **When** a visitor
   submits the public form with a valid bot check, **Then** the registration succeeds and the
   prospect appears in the staff portal.
2. **Given** a request from an origin that is not the frontend's production or preview origin,
   **When** a browser calls the API, **Then** the browser blocks it (cross-origin policy).
3. **Given** a frontend preview deployment of the frontend team's project, **When** it calls
   staging, **Then** the call is allowed; previews of other projects on the same hosting
   platform are not.
4. **Given** a staff member signed in to the portal, **When** they move a prospect, add a note
   and set a follow-up date, **Then** the changes persist and appear in history, as locally.
5. **Given** the Director signed in, **When** they open "IA y Analítica", **Then** the
   indicators, history and predictions show from the demo data and the published model.
6. **Given** a visitor using the public admission assistant, **When** they ask a question,
   **Then** they get an answer from the approved public facts; the external language provider
   stays disabled on staging.

---

### User Story 3 - Staging stays safe and clearly marked as a demo (Priority: P1)

Staging must never be mistaken for a real system or hold real prospects' data. Everyone who
opens the admin sees an "Entorno de demostración" banner. The environment passes a written
security checklist: deployment checks, HTTPS and security headers, strict cross-origin policy,
token lifetime, debug off, no secrets in logs, no personal data in logs. Real email leaves
staging only for addresses on an allow-list.

**Why this priority**: The constitution (IV and Environments) forbids real data on staging and
requires HTTPS, strict CORS and no secrets in the repo. A mistake here is a legal and
institutional risk.

**Independent Test**: Open the admin and see the banner on every page. Run the security
checklist against the live URL and record each result. Register a prospect with an address that
is not on the allow-list and confirm no email leaves the system.

**Acceptance Scenarios**:

1. **Given** any admin page on staging, **When** a superuser or the Director opens it, **Then**
   an "Entorno de demostración" banner is visible, stating that the data is fictitious.
2. **Given** the local environment, **When** the admin is opened, **Then** the banner shows
   only when the environment is configured as a demo; the default for a non-demo environment is
   no banner.
3. **Given** the live staging URL, **When** the security checklist is run, **Then** every item
   passes or has a recorded, accepted exception, and the results are stored in the repository.
4. **Given** plain HTTP, **When** a client calls staging, **Then** it is redirected to HTTPS and
   responses carry the strict-transport and other security headers.
5. **Given** a staff sign-in, **When** the token is issued, **Then** it lasts one 8-hour shift
   and has no refresh, as in feature 001.
6. **Given** a registration whose email is not on the allow-list, **When** its confirmation is
   due, **Then** it is recorded as handled and no email leaves staging; allow-listed addresses
   receive it.
7. **Given** staging, **When** someone tries to load real prospect data (for example the Excel
   import), **Then** the runbook forbids it and only anonymized samples are allowed.

---

### User Story 4 - Scheduled jobs run on staging (Priority: P2)

Every 15 minutes the scheduled job runs the notifications commands of feature 003: it retries
pending confirmation emails, and once a day after 08:00 Lima time (Monday to Saturday) it sends
the staff digest, once per recipient per day.

**Why this priority**: Notifications are part of the demo, but the core flow works without
them.

**Independent Test**: Watch the scheduled job's runs in the platform logs for one morning:
runs every 15 minutes, exits successfully, sends the digest to the allow-listed staff mailbox
exactly once that day, and reports "ya enviado hoy" afterwards.

**Acceptance Scenarios**:

1. **Given** staging is running, **When** 15 minutes pass, **Then** the scheduled job has run
   once, from the same version of the code as the web service.
2. **Given** a weekday after 08:00 Lima time, **When** the job runs, **Then** each staff
   recipient on the allow-list gets the digest once that day, and later runs send nothing more.
3. **Given** a job run fails (for example the email provider is down), **When** the next run
   comes, **Then** it retries what is pending, and the failure is visible in the platform logs
   without personal data.

---

### User Story 5 - The team can operate staging and staff can use the portal (Priority: P2)

A runbook in the repository explains how to create, deploy, configure, seed, reset and
troubleshoot staging, including the free database's 30-day expiry. A staff portal manual and a
Director guide (written with the frontend team) explain day-to-day use. UPG staff and the
Director attend a training session on staging, and the session is recorded (date, attendees,
what was covered, open questions).

**Why this priority**: The roadmap's "done when" includes training. Operating knowledge must
not live only in one team member's head, and FISI TI may take staging over (OQ-3).

**Independent Test**: A team member who did not set up staging follows the runbook to reseed
it and to rotate a secret, without help. A staff member follows the manual to register a
WhatsApp prospect and move it to "Admitido".

**Acceptance Scenarios**:

1. **Given** the runbook, **When** a team member who did not set up staging follows it,
   **Then** they can deploy, reseed demo data, train and publish the model, rotate a secret,
   and read logs, without asking anyone.
2. **Given** the free database is near its expiry, **When** the runbook's expiry procedure is
   followed (recreate and reseed, or upgrade), **Then** staging is back with demo data within
   one hour.
3. **Given** the staff manual, **When** a UPG staff member follows it, **Then** they can sign
   in, find unattended prospects, record a contact, move a prospect, mark it as lost with a
   reason, and set a follow-up.
4. **Given** the Director guide, **When** the Director follows it, **Then** they can read the
   indicators, the history by cycle and the predictions, and manage catalogs in the admin.
5. **Given** the training session, **When** it ends, **Then** a record lists the date,
   attendees, topics covered, and questions or change requests raised.

---

### User Story 6 - The registration endpoint holds a realistic load (Priority: P3)

Before the demo, the team runs a short load smoke test of public registration against a warm
staging service, to confirm a campaign burst would not break it.

**Why this priority**: About 1,000 prospects per cycle is a low load; this is a safety check,
not a scaling project.

**Independent Test**: Warm the service, run the scripted smoke test, and record throughput,
error rate and response times in the repository.

**Acceptance Scenarios**:

1. **Given** a warm staging service and throttling temporarily relaxed for the test's source,
   **When** the smoke test sends registrations at the target rate, **Then** the error rate and
   response times meet SC-005, and the throttle settings are restored afterwards.
2. **Given** the smoke test has run, **When** it finishes, **Then** its synthetic prospects are
   identifiable and removed, or staging is reseeded.

---

### Edge Cases

- **Cold start**: the free web service sleeps after 15 minutes without traffic and takes about
  a minute to wake. The first request after idle may be slow; latency targets apply to a warm
  service only, and the runbook says how to warm it before a demo.
- **Database expiry**: the free database expires 30 days after creation (14 days' grace) and has
  no backups. The runbook gives the date and the procedure; staging holds nothing worth backing
  up.
- **Migrations on start**: a failing migration keeps the new version from starting; the old one
  keeps serving.
- **Scheduled job overlap**: a run that takes longer than 15 minutes must not send a digest or
  confirmation twice (feature 003's locks and once-per-day records cover this).
- **Missing secret**: if a required secret is not set, the service refuses to start with a clear
  log message rather than starting with an unsafe default.
- **Email provider not configured**: if no provider is set, nothing is sent and the scheduled
  job still succeeds.
- **Seeding twice**: the seed commands refuse to run when demo data is already loaded, or are
  no-ops.
- **Frontend preview origins**: only previews of the frontend team's project are allowed, not
  every site on the frontend host's shared domain.
- **Bot check hostnames**: the bot check widget only works on hostnames registered for it; the
  production and preview hostnames must be registered.
- **Staff who leave**: demo accounts and any personal staff accounts can be deactivated from the
  admin.

## Requirements *(mandatory)*

### Functional Requirements

**Environment and deployment**

- **FR-001**: The staging environment MUST be fully declared in one versioned file at the
  repository root: a web service built from the same container image used locally, a
  PostgreSQL 16 database, one scheduled job, and shared settings, all in the `virginia` region
  (ADR-0011).
- **FR-002**: Every secret (application secret key, token signing key, bot-check secret, email
  credentials, demo user password, language-provider key if any) MUST be declared in that file
  as entered in the dashboard and MUST NEVER be committed.
- **FR-003**: The main branch MUST deploy to staging automatically only after the repository's
  automated checks pass on that commit; failing commits MUST NOT deploy.
- **FR-004**: Database migrations MUST be applied before a new version serves traffic, and a
  failing migration MUST leave the previous version serving.
- **FR-005**: The web service MUST report readiness through the existing readiness check, and
  the platform MUST use it to decide when the new version takes traffic.
- **FR-006**: The service MUST refuse to start in the deployed configuration when a required
  secret or setting is missing.

**Frontend integration**

- **FR-007**: Staging MUST accept browser calls only from the frontend's production origin and
  the frontend team's own preview origins.
- **FR-008**: The bot check MUST be configured with staging's real secret and the frontend's
  production and preview hostnames; staging MUST NOT use the test or fake verifier.
- **FR-009**: The runbook MUST state the API address the frontend must use and the frontend
  team MUST be given it, together with the bot check's site key.
- **FR-010**: The staff portal links in emails (feature 003) MUST point at the deployed
  frontend.

**Demo data and safety**

- **FR-011**: Staging MUST hold demo data only: demo users, about 60 demo leads, three synthetic
  past cycles, and a published model trained on them. Loading real prospect data on staging
  MUST be forbidden by the runbook; only anonymized samples are allowed.
- **FR-012**: Every admin page MUST show an "Entorno de demostración" banner when the
  environment is configured as a demo, stating that the data is fictitious. Non-demo
  environments MUST NOT show it by default.
- **FR-013**: Real email MUST leave staging only for addresses on the allow-list
  (feature 003 FR-017a), through a configured provider. With no provider configured, nothing is
  sent.
- **FR-014**: The external language provider of the admission assistant MUST stay disabled on
  staging until feature 006's privacy review (T052) approves it.
- **FR-015**: Staging MUST pass a written security checklist covering at least: the framework's
  deployment checks, debug off, HTTPS redirect and strict-transport header, secure cookies,
  security headers, cross-origin policy limited to FR-007's origins, 8-hour token with no
  refresh, throttling active and seeing the real client address behind the platform's proxy,
  no secrets in the repository, and no personal data in logs. Results MUST be stored in the
  repository.

**Scheduled jobs**

- **FR-016**: One scheduled job MUST run feature 003's scheduler command every 15 minutes, from
  the same code version as the web service, with the same settings.
- **FR-017**: Scheduled job failures MUST be visible in the platform logs, without personal
  data.

**Verification**

- **FR-018**: A scripted load smoke test of public registration MUST exist and its results on a
  warm staging service MUST be recorded in the repository.
- **FR-019**: An end-to-end test of the full flow (public form → portal Kanban → IA y Analítica,
  plus a confirmation email to an allow-listed address and one digest) MUST be run on staging
  with the deployed frontend and recorded in the repository.

**Documentation and training**

- **FR-020**: A runbook in `docs/operations/` MUST cover: creating the environment, secrets and
  how to rotate them, deploy and rollback, seeding and reseeding, training and publishing the
  model, the database expiry procedure, warming before a demo, reading logs, the allow-list,
  and troubleshooting.
- **FR-021**: A staff portal manual and a Director guide MUST exist in `docs/manuals/`, in
  Spanish, written with the frontend team.
- **FR-022**: A training session for UPG staff and the Director MUST be held on staging and
  recorded (date, attendees, topics, questions and change requests).

### Key Entities

- **Staging environment**: the web service, database, scheduled job and shared settings,
  declared in one file; holds demo data only.
- **Demo data set**: demo users, demo leads, synthetic past cycles and the model trained on
  them; recreatable from commands.
- **Security checklist result**: each check, its result, evidence and any accepted exception,
  dated.
- **Training record**: date, attendees, topics covered, questions and change requests.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A merged change is live on staging within 15 minutes of its checks passing, with
  no manual step, in 3 consecutive merges.
- **SC-002**: The full flow (public form → portal Kanban → IA y Analítica) completes on staging
  with the deployed frontend with zero errors, in front of the Director.
- **SC-003**: A team member who did not set up staging can recreate it with demo data from the
  runbook alone in under 1 hour.
- **SC-004**: 100% of security checklist items pass or have a recorded, accepted exception.
- **SC-005**: On a warm service, the registration smoke test (at least 60 registrations over
  5 minutes) has zero server errors and 95% of registrations answer in under 1 second.
- **SC-006**: Over one weekday morning, the scheduled job runs every 15 minutes with no failed
  run, and each allow-listed staff recipient gets exactly one digest.
- **SC-007**: Zero emails reach addresses outside the allow-list during the staging period.
- **SC-008**: Every UPG staff member and the Director who attend training can, unaided,
  complete the manual's core tasks (register, move, note, mark lost, read indicators) on
  staging at the end of the session.

## Assumptions

- **Platform**: Render, as decided in ADR-0011: Docker web service on the free plan (migrations
  run at container start, since the free plan has no pre-deploy step), free PostgreSQL 16 for
  the rehearsal, one cron job (about $1 per month), `virginia` region, default `onrender.com`
  address (OQ-2), team workspace during the course (OQ-3).
- **Plans**: the web service moves to the smallest paid plan if cold starts hurt the final demo;
  the database moves to a paid plan if the demo period passes the 30-day expiry. Both are
  runbook decisions, not code changes.
- **Checks on main**: the automated checks must also run on commits to the main branch (today
  they run on pull requests only) so the platform can wait for them.
- **Frontend**: the frontend team deploys its existing app on Vercel, sets the API address and
  adds the bot check widget (feature 001's only required frontend change). The digest link and
  per-tab session issues found in feature 003's validation are frontend follow-ups and do not
  block this feature.
- **Email**: the provider is chosen at deploy time (OQ-1); a Gmail app password or a free
  transactional provider is acceptable for staging because the allow-list limits recipients to
  team and UPG mailboxes. The sender address is a team or UPG mailbox.
- **Accounts**: staging uses the demo accounts from `seed_demo_data`; personal accounts for UPG
  staff who attend training may be created in the admin with their institutional email, which
  is then added to the allow-list. Staff email addresses are not prospect data.
- **Excel import (004)**: not required for this feature. If 004 is delivered, only an anonymized
  sample may be loaded on staging.
- **Assistant**: deployed with the external provider disabled (feature 006 fallback answers
  only).
- **Load**: about 1,000 prospects per 4-month cycle; a campaign burst of about one registration
  per second is well above expected peaks.
- **Out of scope**: production, custom domains, backups, monitoring beyond the platform's logs,
  real data, and data-residency compliance for real prospects (ADR-0011 defers it to the
  production feature).
