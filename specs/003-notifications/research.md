# Research: Email Notifications (003)

Decisions behind [plan.md](plan.md). Each one follows the baseline: ADR-0005 (email adapter, no
email log table, no broker), ADR-0011 (one Render cron job), overview §6 (app dependencies) and
domain-model §6 (follow-up rules).

## R1. How registration triggers the confirmation without `leads` importing `notifications`

- **Decision**: `apps/leads/signals.py` defines one signal, `lead_registered(lead, created,
  source)`, sent by `register_lead()` inside its transaction. `apps/notifications` connects a
  receiver in `AppConfig.ready()`. The receiver registers an `on_commit` callback that calls
  `send_confirmation(lead.pk, source)` inside a broad exception boundary; unexpected exceptions
  are logged by class and lead reference only, without a traceback or exception message. The
  rules (web form only,
  not already sent, deliverable address) live in `notifications.services.send_confirmation`,
  not in the receiver.
- **Rationale**: overview §6 says `leads` must not import `notifications` and must use "Django
  signals or a small hook registered in `AppConfig.ready()`" for exactly this case. CLAUDE.md
  forbids business rules in signals; the receiver holds none, it only schedules a service call.
  The project has no `ATOMIC_REQUESTS`, so `register_lead()`'s own `@transaction.atomic` is the
  outermost transaction: `on_commit` runs right after the commit, before the view returns, and
  never runs on a rollback (spec edge case).
- **Alternatives considered**: the intake view calling `notifications` directly adds an
  `intake → notifications` edge that overview §6 does not allow (a deviation needing an ADR); a
  hook registry module in `leads` is equivalent to a signal but is custom code.

## R2. Synchronous send with a timeout, retried by the scheduled job

- **Decision**: the confirmation is sent synchronously in `on_commit` with `EMAIL_TIMEOUT = 5`
  seconds. Any exception is caught, logged with the lead's `public_id` and the exception type,
  and the registration response is unchanged. The scheduled job retries leads with a qualifying
  web registration in the last 24 hours, at least 2 minutes after `confirmation_requested_at`, with
  `confirmation_sent_at` empty. `register_lead()` refreshes `confirmation_requested_at` on each
  qualifying web registration while confirmation is still unsent.
- **Rationale**: ADR-0005 decided exactly this. The 2-minute floor keeps the job away from a
  registration whose `on_commit` send is still in progress.
- **Alternatives considered**: a queue table with a worker (a broker in disguise, ADR-0005 rejects
  it); threads after the response (lost on restart, untestable).

## R3. At most one confirmation per lead, even with overlapping senders

- **Decision**: `send_confirmation` opens a transaction, locks the lead row with
  `select_for_update(skip_locked=True)`, returns if the row is locked or `confirmation_sent_at` is
  set, sends, sets `confirmation_sent_at`, commits. The `on_commit` send and the job use the same
  function.
- **Rationale**: FR-003 and SC-004. A row lock held for at most the 5-second timeout is harmless
  at under 20 registrations a day. `skip_locked` means a second sender never waits; it simply
  leaves the lead to whoever holds it. Updating only `confirmation_sent_at` (and `updated_at`)
  never overwrites a concurrent stage change.
- **Alternatives considered**: a conditional `UPDATE … WHERE confirmation_sent_at IS NULL` before
  sending ("claim then send") marks a lead as sent even when the send then fails.
- SMTP acceptance and the database commit cannot be atomic. A process crash between them may
  cause a duplicate on retry; SC-004 guarantees deduplication only after the send is recorded.

## R4. Who gets a confirmation

- **Decision**: a confirmation is attempted when the registration's source is the web form
  (`ConsentSource.WEB_FORM`), the lead has no `confirmation_sent_at`, and the prospect's address
  is deliverable. `Lead.confirmation_requested_at` is set on initial web registration and refreshed
  on a web re-registration while unsent. The retry job uses this timestamp, not `created_via` or
  the lead's original creation date. Staff and import events do not set the timestamp; a later web
  registration of a staff-created lead does.
- An address is **undeliverable** when its domain is the placeholder domain
  (`PLACEHOLDER_EMAIL_DOMAIN`) or a reserved one (RFC 2606/6761: `example.com`, `example.net`,
  `example.org` and the `.invalid`, `.test`, `.example`, `.localhost` TLDs), configurable through
  `NOTIFICATIONS_UNDELIVERABLE_DOMAINS`. Synthetic leads (`created_via = synthetic`) and imports
  never get one.
- **Rationale**: FR-006 and the spec's demo edge case. The demo seed uses `@example.com` and the
  synthetic history uses `@example.invalid`, so seeding sends nothing. A web re-registration on a
  lead first added by staff gets a confirmation and the same retry window as a new web lead.
- **Alternatives considered**: checking `created_via` only (misses the re-registration case);
  checking `created_at` (misses re-registration of older leads); using `updated_at` (changes for
  unrelated lead edits); changing the demo addresses (touches 001 tests for no gain).

## R5. The staging allow-list (FR-017a)

- **Decision**: `EMAIL_ALLOWED_RECIPIENTS` is a comma-separated list of full addresses or
  `@domain` entries. When it is set, the adapter delivers only to matching addresses; any other
  email is **captured**: not sent, logged at INFO as `email captured` with the template name and
  the lead's `public_id`, and returned as handled. A captured confirmation sets
  `confirmation_sent_at` (the confirmation step is done, so it is not retried); a captured digest
  marks the delivery as sent. Empty list: everything is delivered (local Mailpit, a future
  production).
- **Rationale**: the clarification (Q2: C). Treating capture as handled stops retries from
  logging the same capture every 15 minutes for 24 hours.
- **Alternatives considered**: a separate "captured" timestamp on the lead (a schema change for a
  staging-only behaviour); Django's console backend on staging (no real inbox demos at all).

## R6. Email backend and configuration

- **Decision**: `config/settings/base.py` reads `EMAIL_URL` with django-environ, default
  `consolemail://`, so a deployed environment without a provider prints emails instead of failing.
  `local.py` keeps `smtp://mailpit:1025`; tests keep locmem. New settings, all from env:
  `DEFAULT_FROM_EMAIL`, `NOTIFICATIONS_REPLY_TO`, `EMAIL_TIMEOUT` (5), `EMAIL_ALLOWED_RECIPIENTS`,
  `NOTIFICATIONS_UNDELIVERABLE_DOMAINS`, `PORTAL_BASE_URL` (`http://localhost:3000`),
  `UPG_CONTACT_EMAIL`, `UPG_CONTACT_WHATSAPP`, `UPG_CONTACT_HOURS` (demo values), and the digest
  thresholds `DIGEST_UNATTENDED_HOURS` (48), `DIGEST_INACTIVE_DAYS` (3), `DIGEST_SEND_AFTER`
  (`08:00`), `DIGEST_WEEKDAYS` (`0-5`, Monday to Saturday).
- **Rationale**: ADR-0005 (provider through configuration), FR-013, FR-020. The staging provider
  is picked in 005; until then staging prints instead of sending.
- **Alternatives considered**: a provider SDK (a dependency for a choice 005 has not made);
  settings in the admin (a model and UI for values that change once).

## R7. Templates and safety

- **Decision**: Django templates under `apps/notifications/templates/notifications/`, one folder
  per email with `subject.txt`, `body.txt` and `body.html`. Sent as `EmailMultiAlternatives`
  (plain text first, HTML alternative), with `reply_to`. HTML templates autoescape, so names and
  messages are never interpreted (FR-019). Subjects are one line, stripped. Spanish (es-PE)
  copy; dates in Lima time with the `es-PE` locale.
- **Rationale**: built-in Django, no dependency (constitution V).
- **Alternatives considered**: an MJML/markdown pipeline (dependency, no benefit at this volume).

## R8. Digest selection rules

- **Decision**: open leads only (not `admitted`, not `lost`), in this order, each lead in its first
  matching section (FR-008):
  1. **Sin atender**: `stage = new` and `created_at < now − DIGEST_UNATTENDED_HOURS`
  2. **Seguimientos para hoy o vencidos**: `follow_up_at` set and its Lima date ≤ today
  3. **Sin actividad**: `last_activity_at < now − DIGEST_INACTIVE_DAYS`
  Sorted oldest first within each section. Implemented as one selector,
  `notifications.selectors.digest_leads(now)`, returning the leads with prospect, program and
  assignee in one query; sections are assigned in Python.
- **Rationale**: domain-model §6 and the portal's own "sin atender" (48 h) rule. `last_activity_at`
  is already updated by every transition, note and re-registration (001).
- **Alternatives considered**: three queries with exclusions (more SQL, same result).

## R9. Digest recipients

- **Decision**: a lead assigned to an active member of "Personal UPG" with an email who is not
  also in the Director group goes to that user only. Every other lead (unassigned, or assignee
  inactive, without email, outside that group, or in the Director group) goes to every active
  eligible member of "Personal UPG" with an email. The Director is not a recipient even when also
  in "Personal UPG" (clarification Q1: A). A staff address that is undeliverable by the R4 rules
  (for example `@example.com`) counts as "without email", so it never fails a run. A recipient with
  no leads gets nothing. No recipients at all: skip and log a warning.
- **Rationale**: FR-009 and the spec edge cases. The portal cannot assign leads yet, so today every
  "Personal UPG" member receives the full list.

## R10. Once per recipient per day, with retries and overlap

- **Decision**: new model `notifications.DigestDelivery(recipient, day, sent_at)` with a unique
  constraint on `(recipient, day)`. For each recipient: `get_or_create(recipient, day)`, then in a
  transaction lock that row with `select_for_update(skip_locked=True)`; skip if locked or
  `sent_at` is set; send; set `sent_at`. A failed send leaves `sent_at` empty, so a later run the
  same day retries only that recipient. `day` is the Lima date; earlier days are never revisited,
  so missed days are not sent later (FR-011, FR-012).
- The digest is **due** when the Lima weekday is in `DIGEST_WEEKDAYS` and the Lima time is at or
  after `DIGEST_SEND_AFTER`.
- **Rationale**: per-recipient state is needed for "retry only the ones who did not get it". The
  row holds no content and no address, only a user ID and a date, so it is not the email log ADR-0005
  rules out (that decision is about confirmations, which use `Lead.confirmation_sent_at`).
- As with confirmation, a process crash after SMTP acceptance but before `sent_at` is committed
  can cause a duplicate digest on retry. The marker prevents duplicates after a completed send.
- **Alternatives considered**: one row per day (cannot retry a single recipient); a PostgreSQL
  advisory lock around the whole run (prevents overlap but not the per-recipient retry, so it would
  be extra, not instead).

## R11. One command for the cron job

- **Decision**: `manage.py run_scheduled_jobs [--dry-run] [--digest-now]` in `apps/notifications`.
  Each run: (1) retry pending confirmations; (2) send the digest if due. `--digest-now` ignores the
  weekday and time window (for demos and the quickstart) but still sends at most once per recipient
  per day. `--dry-run` reports counts and sends and records nothing. Each part runs even if the
  other fails; the command prints counts only and raises `CommandError` (exit status 1) when any
  part failed, so Render marks the run as failed. `render.yaml` and the cron schedule
  (`*/15 * * * *`) belong to 005.
- **Rationale**: FR-014–FR-016, ADR-0011 (a single cron job). The cron schedule is in UTC and the
  time window is checked in Lima time inside the command, so no UTC arithmetic is needed in
  `render.yaml`.
- **Alternatives considered**: separate commands per job, each needing its own cron entry (ADR-0011
  allows one cron job on the plan).

## R12. Logging without personal data

- **Decision**: logger `apps.notifications`. Events: `confirmation sent`, `confirmation failed`,
  `email captured`, `digest sent`, `digest failed`, `digest skipped: no recipients`, with
  `extra` holding only `lead` (public ID), `recipient` (user ID), `template`, `error` (exception
  class name) and counts. Never the address, name, subject text or exception message, which may
  echo the address.
- **Rationale**: constitution IV, FR-018, SC-006. A test captures the logs of a full run and checks
  that no address or name appears.

## R13. Demo data for the digest and the 002 page

- **Decision**: `seed_demo_data` (001) keeps creating everything through the services, then spreads
  each demo lead over the past 3 weeks with a new `leads` service, `backdate_lead(lead, created_at,
  first_response)`: in the same transaction, it moves the lead's `created_at`, its transitions and
  notes back so the lead is created on the chosen date, the first contact comes after a realistic
  delay (median about 1 day), later activity keeps its order, and `last_activity_at` and
  `first_contacted_at` follow. Follow-up dates are set after backdating. Roughly a third of the
  `new` leads end up older than 48 h and some open leads have no activity for more than 3 days.
- **Rationale**: the spec's "done when" runs the digest on demo data, which today has no leads
  older than a few seconds. It also fixes the issue found in the 002 end-to-end run (every open lead
  provisional at 25 %, median first response 0 h). As in 002's `insert_historical_leads`, timestamps
  are set only on rows created in the same transaction, so stored append-only history is never
  edited. The service runs only when `DEMO_DATA_ALLOWED` is true, only moves dates backwards, and
  only accepts leads created less than an hour ago, so it cannot rewrite older history.
- **Alternatives considered**: rewriting the seed on `insert_historical_leads` (history would show
  the origin label instead of the staff member who acted); test factories only (the quickstart could
  not show the digest on the demo).
