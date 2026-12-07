# Tasks: Email Notifications

**Input**: `specs/003-notifications/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`,
`contracts/run_scheduled_jobs.md`, `contracts/emails.md`, `quickstart.md`).

**Prerequisite**: `main` at `18fb9fa` or later (001, 002 and 006 merged).

**Tests**: Constitution III and the user's request: domain-rule tests (who gets a confirmation,
once-only, retry window, digest sections, recipients, once per day, allow-list, log privacy) are
written first and must be seen failing before the implementation task that follows them. No HTTP
endpoint is added, so there are no new contract tests; the existing registration contract and API
tests must stay green. Tests run on the Compose PostgreSQL, with Django's locmem email backend.
Services take an explicit `now` (aware datetime) so time rules are tested without a clock library.

**Format**: `[P]` = may run in parallel with neighbouring `[P]` tasks (different files, no
unfinished dependency). `[US1]` confirmation email (P1), `[US2]` daily digest (P1), `[US3]`
scheduled command (P2). Paths are relative to the repository root. Research ids (R1–R13) point to
`research.md`; DM § to `data-model.md`.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: The new app, settings and environment variables.

- [X] T001 Create the `apps/notifications/` app: `__init__.py`, `apps.py` with `NotificationsConfig` (label `notifications`, `default_auto_field` as in the other apps, empty `ready()` for now), `models.py`, `email.py`, `services.py`, `selectors.py`, `receivers.py`, `admin.py`, `management/__init__.py`, `management/commands/__init__.py`, `templates/notifications/`, `tests/__init__.py`. Register `apps.notifications` in `INSTALLED_APPS` in `config/settings/base.py`. It may import only `leads`, `accounts`, `catalog` (read) and `core` (plan, Constitution Check).
- [X] T002 [P] Add the settings of DM §5 to `config/settings/base.py`, all read with django-environ: `vars().update(env.email_url("EMAIL_URL", default="consolemail://"))` (keep `local.py`'s Mailpit default and `test.py`'s locmem backend overriding it), `EMAIL_TIMEOUT` (int, 5), `DEFAULT_FROM_EMAIL` (`"Posgrado FISI <admision@posgrado.demo>"`), `NOTIFICATIONS_REPLY_TO` (`"admision@posgrado.demo"`), `EMAIL_ALLOWED_RECIPIENTS` (list, empty), `NOTIFICATIONS_UNDELIVERABLE_DOMAINS` (list, default `["example.com", "example.net", "example.org", ".invalid", ".test", ".example", ".localhost"]`), `PORTAL_BASE_URL` (`"http://localhost:3000"`, stored without a trailing slash), `UPG_CONTACT_EMAIL`, `UPG_CONTACT_WHATSAPP`, `UPG_CONTACT_HOURS` (demo values, e.g. `"admision@posgrado.demo"`, `"+51 999 999 999"`, `"lunes a viernes de 9:00 a 17:00"`), `DIGEST_UNATTENDED_HOURS` (48), `DIGEST_INACTIVE_DAYS` (3), `DIGEST_SEND_AFTER` (`"08:00"`), `DIGEST_WEEKDAYS` (`"0-5"`). Make sure `check --deploy` with production settings still passes (R6).
- [X] T003 [P] Document the new variables in `.env.example` under the existing "Email" heading with one-line comments: `EMAIL_ALLOWED_RECIPIENTS` (empty locally; staging: the team's and the Director's addresses or `@domain` entries, FR-017a), sender, reply-to, `PORTAL_BASE_URL`, the UPG contact values and the four digest settings. No secrets.

**Checkpoint**: `python manage.py check` passes with `apps.notifications` installed; the full suite still passes.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The email adapter, the registration signal and the digest delivery table, which every story needs.

### Email adapter (R5, R6, R7, R12)

- [X] T004 [P] Write `apps/notifications/tests/test_email.py` for `send_email(template, to, context, *, ref) -> Outcome` (`Outcome` an enum `SENT`, `CAPTURED`, `UNDELIVERABLE`) in `apps/notifications/email.py`, using a tiny test template set under `apps/notifications/tests/templates/` (via `settings.TEMPLATES` override or an existing template) and locmem: sends one `EmailMultiAlternatives` with plain-text body and one `text/html` alternative, subject stripped to one line, `from_email = DEFAULT_FROM_EMAIL`, `reply_to = [NOTIFICATIONS_REPLY_TO]`; HTML escapes `<script>` from context while the text body shows it literally; undeliverable addresses return `UNDELIVERABLE` and send nothing for each default domain (`x@example.com`, `x@demo.invalid`, `x@a.test`) and for `PLACEHOLDER_EMAIL_DOMAIN` (`987654321@sin-correo.local`); with `EMAIL_ALLOWED_RECIPIENTS=["team@upg.pe", "@posgrado.demo"]` a matching full address and a matching domain are `SENT`, another address is `CAPTURED` and nothing is sent; with the list empty every deliverable address is `SENT`; matching is case-insensitive; a backend raising `SMTPException` propagates the exception (callers decide). Observe failures.
- [X] T005 Implement `apps/notifications/email.py`: `Outcome`, `is_deliverable(address)` (domain equals an entry, or ends with an entry starting with `.`, or equals `PLACEHOLDER_EMAIL_DOMAIN`), `is_allowed(address)`, and `send_email` rendering `notifications/<template>/subject.txt`, `body.txt`, `body.html` with `render_to_string`; on `CAPTURED` log INFO `"email captured"` with `extra={"template": template, "ref": ref}` only (never the address or subject). Uses `connection.send_messages` through `EmailMultiAlternatives.send()` so `EMAIL_TIMEOUT` applies. T004 passes.

### Registration signal (R1, DM §4)

- [X] T006 [P] Write `apps/leads/tests/test_signals.py`: a receiver connected in the test (disconnected after) records calls; a web registration through `register_lead(data, source=ConsentSource.WEB_FORM)` sends `lead_registered` once with `lead`, `created=True`, `source="web_form"` and records `confirmation_requested_at`; a re-registration of the same prospect, program and cycle sends it with `created=False` and refreshes that time only while `confirmation_sent_at` is null; a staff registration sends it with `source="staff"` and does not set the request time; a registration that fails validation sends nothing; the signal is sent inside the transaction (a receiver that calls `transaction.get_connection().in_atomic_block` sees `True`). Observe failures.
- [X] T007 Add nullable `Lead.confirmation_requested_at` to `apps/leads/models.py` and reversible `apps/leads/migrations/0003_lead_confirmation_requested_at.py` (existing rows null; no API field). In `apps/leads/services.py`, set it for a new web lead or refresh it on an unconfirmed web re-registration inside the registration transaction, without changing it on staff/import events or after confirmation. Create `apps/leads/signals.py` with `lead_registered = Signal()` (arguments `lead`, `created`, `source`; receivers must not write leads) and send it at the end of `_register()` (`lead_registered.send(sender=Lead, lead=result.lead, created=result.created, source=source)`) once per successful registration, including the retry after a dedup `IntegrityError`. `leads` must not import `notifications`. T006 and all `apps/leads` and `apps/intake` tests pass.

### Digest delivery table (R10, DM §1)

- [X] T008 [P] Add `DigestDelivery` to `apps/notifications/models.py` exactly as DM §1: `recipient` FK to `settings.AUTH_USER_MODEL` (`on_delete=CASCADE`, `related_name="digest_deliveries"`), `day` (`DateField`), `sent_at` (`DateTimeField(null=True, blank=True)`), `created_at` (`auto_now_add`); `UniqueConstraint(fields=["recipient", "day"], name="one_digest_per_recipient_per_day")`; Spanish `verbose_name`s. Generate the reversible migration `apps/notifications/migrations/0001_initial.py`. Register a read-only admin in `apps/notifications/admin.py` (list `recipient`, `day`, `sent_at`; no add, change or delete permissions; superusers only). `makemigrations --check` is clean.

**Checkpoint**: Adapter, signal and table exist; the full suite passes.

## Phase 3: User Story 1 - Confirmation after registering (Priority: P1) 🎯 MVP

**Goal**: Every web registrant receives one confirmation, the lead records it, failures never affect the registration, and failed sends are retried for 24 hours.

**Independent test**: Quickstart Q1 and Q2: a local registration shows exactly one confirmation in Mailpit with the right code, program and brochure; with Mailpit stopped the registration still succeeds and a later retry delivers it once.

### Tests for User Story 1 (write first, observe failures)

- [X] T009 [P] [US1] Write `apps/notifications/tests/test_confirmation.py` for `notifications.services.send_confirmation(lead_id, source, now) -> Outcome | None`, with leads from `LeadFactory`/`ProspectFactory` (set `confirmation_requested_at` for qualifying web cases) and locmem: a web lead with a deliverable address gets one email to `prospect.email_normalized` and `confirmation_sent_at == now`; a lead with `confirmation_sent_at` already set gets nothing and the field is unchanged (returns `None`); `source="staff"` and `source="import"` send nothing; leads with `created_via="synthetic"` or `"import"`, or a null request time, send nothing; an undeliverable address sends nothing and leaves `confirmation_sent_at` null; an allow-list miss is `CAPTURED`: nothing sent, `confirmation_sent_at == now` (R5); a backend raising `SMTPException` (or `TimeoutError`, `OSError`) is caught: returns `None`, field stays null, one WARNING `"confirmation failed"` with `extra` holding only `lead` (public ID) and `error` (exception class name); only `confirmation_sent_at` and `updated_at` change (a concurrent stage change made between load and save is kept); a lead locked by another transaction (`select_for_update` held in a second connection, e.g. a thread with its own connection) is skipped, not waited for (R3). Observe failures.
- [X] T010 [P] [US1] Write `apps/notifications/tests/test_templates.py` for the confirmation content per `contracts/emails.md` §1: subject `"Recibimos tu solicitud · Posgrado FISI (PG-…)"`; body has `"Hola, {first_name}:"`, the public ID, `"Programa: {program.name}"` and `"Brochure: {brochure_url}"` when the program has one; no `"Brochure:"` line when `brochure_url` is blank; the orientation sentence when `program` is null; the preferred-contact label (`WhatsApp`, `correo`, `llamada`); the UPG contact block from settings; the privacy line with `{PORTAL_BASE_URL}/privacidad/`; both text and HTML parts carry the same facts; a first name `"<b>Ana</b>"` is escaped in HTML. Observe failures.
- [X] T011 [P] [US1] Write `apps/notifications/tests/test_registration_email.py` (integration through the receiver): with `django_capture_on_commit_callbacks(execute=True)`, a public registration via `register_lead(..., source=WEB_FORM)` sends exactly one email after commit; a registration inside a transaction that is rolled back sends nothing; a re-registration of a lead already confirmed sends nothing; a re-registration of a lead not yet confirmed sends one, including an older staff-created lead; a staff quick-add sends nothing; through the API (`POST /api/v1/registrations/` with `FakeVerifier`) the response is the usual `201` body whether the backend works, raises `SMTPException`, or raises an unexpected template/database exception in the on-commit callback. The unexpected case logs only the lead reference and exception class, without traceback or personal data, and leaves the confirmation eligible for retry. Observe failures.
- [X] T012 [P] [US1] Write `apps/notifications/tests/test_retry.py` for `selectors.confirmation_candidates(now)` and `services.retry_confirmations(now, dry_run=False) -> ConfirmationCounts(pending, sent, captured, undeliverable, failed)`: candidates have `confirmation_sent_at` null and `now - 24h <= confirmation_requested_at <= now - 2min`; a request 23 h old is retried, one 25 h old is not, one 1 minute old is not; re-registering an older web lead or an originally staff-created lead refreshes the window and makes a failed send eligible; leads with only staff/import/synthetic registrations have a null request time and are never candidates; counts are correct for a mix (one sent, one captured, one undeliverable, one failing backend); `dry_run=True` sends nothing and writes nothing but reports the same `pending` count; a second call after success reports 0 pending. Observe failures.

### Implementation for User Story 1

- [X] T013 [US1] Create the confirmation templates `apps/notifications/templates/notifications/confirmation/subject.txt`, `body.txt` and `body.html` with the copy of `contracts/emails.md` §1 (es-PE, plain HTML with inline styles only, no images or external assets); context: `first_name`, `public_id`, `program_name`, `brochure_url`, `contact_label`, `contact` (email, whatsapp, hours), `privacy_url`. T010 passes once T014 builds the context.
- [X] T014 [US1] Implement `send_confirmation(lead_id, source, now)` in `apps/notifications/services.py` per R3–R5: return `None` unless `source == ConsentSource.WEB_FORM`; in `transaction.atomic()`, load the lead with `select_related("prospect", "program")` and `select_for_update(skip_locked=True, of=("self",))`; return `None` if not found (locked), `confirmation_sent_at` set, `confirmation_requested_at` null, or `created_via` is synthetic/import; build the context; call `send_email("confirmation", ...)` with `ref=lead.public_id`; on `SENT` or `CAPTURED` set `confirmation_sent_at = now` and `save(update_fields=["confirmation_sent_at", "updated_at"])`, log INFO `"confirmation sent"` (`extra={"lead": public_id}`); on `UNDELIVERABLE` change nothing; catch `(SMTPException, OSError, TimeoutError)` → log WARNING `"confirmation failed"` with `lead` and `error=type(exc).__name__`, return `None`. T009 passes.
- [X] T015 [US1] Implement the receiver in `apps/notifications/receivers.py`: `on_lead_registered(sender, lead, created, source, **kwargs)` registers an on-commit callback only when `source == ConsentSource.WEB_FORM`. The callback calls `send_confirmation(lead.pk, source, None)` (`now=None` means `timezone.now()` at send time) inside `try/except Exception`; on an unexpected failure it logs WARNING with only the lead public ID and exception class, without `exc_info` or exception text, and returns normally so a committed registration still gets its usual response. Connect the receiver in `NotificationsConfig.ready()` with a `dispatch_uid`. T011 passes; all `apps/intake` tests still pass.
- [X] T016 [US1] Implement `confirmation_candidates(now)` using `confirmation_requested_at` and `retry_confirmations(now, dry_run=False)` in `apps/notifications/services.py` (a `ConfirmationCounts` dataclass; each candidate through `send_confirmation(..., source=ConsentSource.WEB_FORM, now=now)`, classifying the outcome; in `dry_run` classify deliverability and allow-list without sending or writing). T012 passes.

**Checkpoint**: US1 works end to end with locmem; quickstart Q1 and Q2 can be run once US3's command exists (Q1 needs only the server).

## Phase 4: User Story 2 - Daily digest of leads that need attention (Priority: P1)

**Goal**: Each "Personal UPG" member (or the assigned staff member) receives one digest per working day, with the leads in three sections, at most once per day.

**Independent test**: Quickstart Q3: with backdated demo data (Phase 6) or factories, the digest goes once to `personal@posgrado.demo` with sections and counts that match the rules; a second run the same day sends nothing.

### Tests for User Story 2 (write first, observe failures)

- [X] T017 [P] [US2] Write `apps/notifications/tests/test_digest_selection.py` for `selectors.digest_leads(now)` and `services.digest_sections(leads, now)` with a fixed `now` (a Monday 09:00 Lima, aware): a `new` lead created 49 h ago → *Sin atender*; created 47 h ago → not listed (unless another rule matches); an open lead with `follow_up_at` today 18:00 Lima → *Seguimientos*; `follow_up_at` 5 days ago → *Seguimientos* (overdue 5 days); `follow_up_at` tomorrow → not by that rule; `last_activity_at` 4 days ago → *Sin actividad*; 2 days ago → not listed; a `new` lead 3 days old with an overdue follow-up and no activity appears only in *Sin atender* (priority); `admitted` and `lost` leads with old dates never appear; each section sorted oldest first; `digest_leads` runs in a constant number of queries for 50 leads (`django_assert_max_num_queries`). Thresholds come from settings (override `DIGEST_UNATTENDED_HOURS=24` and check the boundary moves). Observe failures.
- [X] T018 [P] [US2] Write `apps/notifications/tests/test_digest_recipients.py` for `selectors.digest_recipients(leads) -> dict[User, list[Lead]]` (R9): an unassigned lead goes to every active "Personal UPG" member with an email who is outside the Director group; a lead assigned to such an eligible member goes only to that user; a lead assigned to an inactive user, one without email, or anyone in the Director group is treated as unassigned; a Director never receives a digest, including when assigned the lead or also in "Personal UPG"; inactive "Personal UPG" members get nothing; recipients with no leads are absent from the result; no eligible members → empty result. Observe failures.
- [X] T019 [P] [US2] Write `apps/notifications/tests/test_digest_delivery.py` for `services.send_digests(now, force=False, dry_run=False) -> DigestCounts(recipients, sent, already_sent, captured, failed, due)`: not due on Sunday 10:00 Lima, nor Monday 07:59 Lima (returns `due=False`, sends nothing, writes nothing); due Monday 08:00 and Saturday 08:00; `force=True` sends on Sunday; two calls the same Lima day send one email per recipient and the second reports `already_sent`; a call the next day sends again (new `DigestDelivery` row) and never sends a digest for a missed day; a recipient whose send raises gets a pending row (`sent_at` null), the others still receive theirs, `failed == 1`, and a second call that day sends only to that recipient; an allow-list miss counts as `captured` and marks the row sent; a row locked by another transaction is skipped; `dry_run=True` sends nothing and creates no rows; no recipients → logs WARNING `"digest skipped: no recipients"` and sends nothing. Observe failures.
- [X] T020 [P] [US2] Extend `apps/notifications/tests/test_templates.py` for the digest content per `contracts/emails.md` §2: subject with the Spanish Lima date (`"lunes 7 de diciembre"`) and total; greeting with `display_name`; summary counts; only non-empty sections, in order; each line has full name, program `short_name` or `"Por definir (orientación)"`, the right waiting text (`registrado hace N días`, `programado para el dd-mmm (hoy | vencido hace N días)`, `sin actividad hace N días`) and the link `{PORTAL_BASE_URL}/portal/interesado/?id={public_id}`; footer with the portal link; names escaped in HTML. Observe failures.

### Implementation for User Story 2

- [X] T021 [US2] Implement `digest_leads(now)` in `apps/notifications/selectors.py` (one query: open stages only, `Q(stage=NEW, created_at__lt=now - unattended) | Q(follow_up_at__lt=<start of tomorrow, Lima>) | Q(last_activity_at__lt=now - inactive)`, `select_related("prospect", "program", "assigned_to")`) and `digest_sections(leads, now)` in `apps/notifications/services.py` returning the three ordered lists with each lead in its first matching section (R8). T017 passes.
- [X] T022 [US2] Implement `digest_recipients(leads)` in `apps/notifications/selectors.py` using `PERSONAL_GROUP` and `DIRECTOR_GROUP` from `apps.accounts.services`; exclude Director members even if they also belong to "Personal UPG" and treat leads assigned to them as unassigned (R9). T018 passes.
- [X] T023 [US2] Create the digest templates `apps/notifications/templates/notifications/digest/subject.txt`, `body.txt`, `body.html` per `contracts/emails.md` §2 (dates formatted in Lima time with Spanish month and weekday names; use Django's `date` filter under `translation.override("es")` or explicit Spanish name tables, whichever renders `"lunes 7 de diciembre"` reliably). T020 passes once T024 builds the context.
- [X] T024 [US2] Implement `send_digests(now, force=False, dry_run=False)` in `apps/notifications/services.py` per R10: due check (Lima weekday in the parsed `DIGEST_WEEKDAYS` range, Lima time ≥ `DIGEST_SEND_AFTER`) unless `force`; `day = localdate(now)`; per recipient: `DigestDelivery.objects.get_or_create(recipient=user, day=day)`, then in `transaction.atomic()` re-select it with `select_for_update(skip_locked=True)`; skip when locked or `sent_at` set (count `already_sent`); `send_email("digest", user.email, context, ref=f"user:{user.pk}")`; set `sent_at` on `SENT`/`CAPTURED`; on failure log WARNING `"digest failed"` with `recipient` (user ID) and `error` class, leave pending; INFO `"digest sent"` with `recipient` and per-section counts only. `dry_run` computes recipients and counts only. T019 passes.

**Checkpoint**: US2 works with locmem and factories; quickstart Q3 needs US3's command and the Phase 6 demo dates.

## Phase 5: User Story 3 - One command for scheduled work (Priority: P2)

**Goal**: `run_scheduled_jobs` runs both jobs for the Render cron job, with a preview, counts-only output and a failing exit status when something failed.

**Independent test**: Run it twice by hand: the first run works, the second reports nothing to do; `--dry-run` sends and records nothing.

### Tests for User Story 3 (write first, observe failures)

- [X] T025 [P] [US3] Write `apps/notifications/tests/test_command.py` with `call_command("run_scheduled_jobs", ...)` and `timezone.now` patched to fixed instants (patch `apps.notifications.management.commands.run_scheduled_jobs.timezone.now`): output lines match `contracts/run_scheduled_jobs.md` (Spanish, counts only, `"no corresponde ahora"` when not due); `--digest-now` sends on a Sunday; `--dry-run` lines start with `"(simulación)"` and nothing is sent or written; when the digest raises unexpectedly the confirmations part still runs and the command raises `CommandError`; when one confirmation fails the digest still runs and the command raises `CommandError`; a clean run returns normally; running twice reports `ya enviado hoy` and 0 pending. Observe failures.
- [X] T026 [P] [US3] Write `apps/notifications/tests/test_privacy.py`: build a scenario with web leads (deliverable, undeliverable, captured, failing) and digest leads with distinctive names, emails and phones; run `run_scheduled_jobs --digest-now` and a failing registration under `caplog` at DEBUG; assert no prospect name, email, phone, message text or staff email appears in `caplog.text` or in the command output (SC-006, R12). Also assert `apps/leads` contains no import of `apps.notifications` (scan `apps/leads/**/*.py` for `notifications`). Observe failures where applicable.

### Implementation for User Story 3

- [X] T027 [US3] Implement `apps/notifications/management/commands/run_scheduled_jobs.py` per `contracts/run_scheduled_jobs.md`: options `--dry-run`, `--digest-now`; `now = timezone.now()`; run `retry_confirmations(now, dry_run)` and `send_digests(now, force=digest_now, dry_run)` each in its own `try`, logging unexpected exceptions with the class name only; print the two Spanish summary lines; raise `CommandError` listing the failed parts (counts) if any part raised or reported `failed > 0`. T025 and T026 pass.

**Checkpoint**: All three stories work; quickstart Q1–Q5 can run.

## Phase 6: Demo data with realistic dates (supports US2's quickstart, R13)

**Purpose**: Leads of different ages in the demo, so the digest and the 002 page show realistic data.

- [X] T028 [P] Write `apps/leads/tests/test_backdate_lead.py` for `leads.services.backdate_lead(public_id, created_at, first_response)`: refuses (`PermissionDenied` or `ValidationError` with a clear message) when `DEMO_DATA_ALLOWED` is false, when the lead is more than an hour old, or when `created_at` is not earlier than the lead's current `created_at`; on a lead with transitions `new → contacted → follow_up` and notes, moves `Lead.created_at` to the given date, keeps transitions and notes in their original order with strictly increasing times, the first contact (first transition out of `new` or first contact note) lands at `created_at + first_response`, later events stay after it and not in the future; `first_contacted_at` and `last_activity_at` are recomputed; `follow_up_at` is not touched; `leads.selectors.with_reached` and `ia.predictions.prediction_facts` read the moved dates. Observe failures.
- [X] T029 Implement `backdate_lead` in `apps/leads/services.py` per DM §3 (one transaction, `select_for_update` on the lead, `QuerySet.update` on its transitions and notes with the shifted times; the creation transition gets `created_at`). T028 passes.
- [X] T030 Update `apps/leads/management/commands/seed_demo_data.py`: after each lead is registered and walked, call `backdate_lead` with a creation date spread over the past 21 days (seeded `random.Random`, a third of the `new` leads older than 48 h, a few open leads whose last activity is more than 3 days old) and a first response drawn around 24 h (lognormal, capped so it stays before now); keep `_schedule` after backdating so follow-up dates stay relative to today. Update `apps/leads/tests/test_seed_demo_data.py`: existing assertions still hold, plus: some `new` leads are older than 48 h, some open leads have `last_activity_at` older than 3 days, the median first response is between 6 and 72 hours, and seeding sends no email (locmem outbox empty, R4).

**Checkpoint**: `seed_demo_data` produces a digest with all three sections; the 002 "IA y Analítica" page shows a spread of probabilities.

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T031 [P] Update `docs/architecture/overview.md`: §6 dependency diagram adds `notifications --> accounts` (staff recipients, read only) with a one-line note; §7.3 names the command `run_scheduled_jobs` with `--digest-now`/`--dry-run` and the `DigestDelivery` marker; §7.1 notes the `lead_registered` signal and guarded on-commit callback. Update `docs/architecture/domain-model.md` §6 to describe `Lead.confirmation_requested_at` and the retry window from the latest qualifying web registration. Update `docs/architecture/roadmap.md` 003 status (implemented; Render cron in 005). Add `run_scheduled_jobs` (with `--dry-run` and `--digest-now`) to the commands block of `CLAUDE.md`.
- [X] T032 [P] Add an `EMAIL_ALLOWED_RECIPIENTS` and provider note to `specs/003-notifications/quickstart.md`'s Q4 if the implementation changed any detail, and record for 005 in `docs/architecture/roadmap.md` §005: Render cron `*/15 * * * *` running `python manage.py run_scheduled_jobs`, `EMAIL_URL` for the chosen provider, and `EMAIL_ALLOWED_RECIPIENTS` set on staging.
- [X] T033 Run quickstart Q1–Q5 on Docker Compose with Mailpit and record the results (messages seen, counts printed, timings, log check) in a "Validation log" section of `specs/003-notifications/quickstart.md`.
- [X] T034 Run all quality gates from `CLAUDE.md` (ruff check, ruff format --check, pytest with coverage ≥ 80 % for `apps/*` and for `apps/notifications`, `makemigrations --check`, `spectacular --validate --fail-on-warn`, `check --deploy` with production settings) and fix any failure.

## Dependencies & Execution Order

- **Setup (T001–T003)** → **Foundational (T004–T008)** → stories.
- **US1 (T009–T016)** needs T004–T007. **US2 (T017–T024)** needs T004–T005 and T008; it does not need US1. **US3 (T025–T027)** needs the services of US1 (T016) and US2 (T024).
- **Phase 6 (T028–T030)** needs only Foundational (T007, because seeding goes through `register_lead`, which now sends the signal); it can run in parallel with US1/US2, and must finish before T033.
- **Polish** last; T033 needs everything.
- Within each story: tests first (observe failures), then implementation in the listed order.

## Parallel Execution Examples

- Foundational: T004, T006 and T008 in parallel (different apps and files); then T005 and T007.
- US1: T009, T010, T011, T012 in parallel; then T013 → T014 → T015 → T016.
- US2: T017, T018, T019, T020 in parallel; then T021, T022, T023 in parallel; then T024.
- US3: T025 and T026 in parallel; then T027.
- Phase 6 can run alongside US1/US2 (T028 → T029 → T030).
- Polish: T031 and T032 in parallel; then T033 → T034.

## Implementation Strategy

1. **MVP**: Setup + Foundational + US1 gives the confirmation email (the roadmap's first "done when"), testable with Mailpit by registering.
2. Add **US2** (digest) and **US3** (command) to complete the second "done when" and make retries run.
3. Add the **demo dates** so the quickstart's digest has data, then **Polish**.
4. Commit per phase (Conventional Commits), as in 001, 002 and 006.
