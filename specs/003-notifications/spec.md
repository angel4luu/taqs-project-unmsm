# Feature Specification: Email Notifications

**Feature Branch**: `003-notifications`

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "003-notifications: email notifications for the admissions CRM, per roadmap.md §003. (1) Confirmation email to every web registrant after the registration commits (on_commit, with retry), recorded in Lead.confirmation_sent_at, sent through the notifications adapter (Django email backend; Mailpit locally). (2) Daily reminder digest to staff: unattended leads (more than 48 h in NEW), stale leads, and follow-ups due or overdue. (3) run_scheduled_jobs management command run by the single Render cron job (ADR-0011), idempotent so the digest goes out once per day. No Celery or Redis. Never log personal data. Done when a local registration delivers a confirmation email to Mailpit and running the scheduler by hand sends the right digest once per day."

**Depends on**: feature 001 (registration, leads, stages, notes, follow-up dates, staff users and
roles). This feature reads that data and records the latest qualifying web registration time
and the confirmation handling time on the lead.

**Baseline**: [ADR-0005](../../docs/adr/0005-scheduled-jobs-and-email.md) (email adapter, no email
log table, no task queue), [ADR-0011](../../docs/adr/0011-hosting-render.md) (one scheduled job on
the hosting platform), [domain-model.md §6](../../docs/architecture/domain-model.md#6-follow-up-rules)
(follow-up rules) and [overview.md §7.1 and §7.3](../../docs/architecture/overview.md).

## Context

Today a prospect who fills in the public form sees a thank-you message with a reference code, and
nothing else happens until a staff member writes to them. The UPG's analysis found that prospects
wait, get no written confirmation, and that nobody notices leads left unattended. The portal
already flags leads "sin atender" (more than 48 h in *Nuevo*) and shows upcoming follow-ups, but
only to someone who opens it.

This feature adds two emails:

1. A **confirmation email** to the prospect right after a web registration, so they know the
   request arrived, have their reference code, the brochure of the program they chose and the
   UPG's contact details.
2. A **daily reminder digest** to the staff, listing the leads that need attention that day.

There is no frontend change: both emails are sent by the backend. Volume is small: about 1,000
registrations per semester (under 20 confirmations a day) and one digest per staff member per day.

## Clarifications

### Session 2026-12-07

- Q: Who receives the daily digest? → A: "Personal UPG" only, as in `domain-model.md` §6; the
  Director does not receive it (FR-009).
- Q: Should staging deliver emails to real inboxes? → A: Only to an allow-list of addresses (the
  team and the Director); every other email is captured, not delivered (FR-017a).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A prospect receives a confirmation after registering (Priority: P1)

A prospect fills in the public registration form. Within a minute they receive an email in
Spanish that thanks them, repeats their reference code, names the program they chose with a link
to its brochure (or says an advisor will help them choose, if they picked orientation), says how
they will be contacted, and gives the UPG's contact details.

**Why this priority**: It is the first thing every prospect experiences after the form, and the
UPG has no written acknowledgement today. It is also the roadmap's "done when" condition.

**Independent Test**: Register through the public form on a local environment and check that the
local mail catcher shows exactly one confirmation email to that address with the right reference
code, program and brochure link.

**Acceptance Scenarios**:

1. **Given** a new prospect, **When** they register through the public form, **Then** one
   confirmation email is sent to the address they gave, with their reference code, chosen program
   and its brochure link, preferred contact method and the UPG contact details, and the lead
   records when it was sent.
2. **Given** a prospect who chose "Aún no lo decido; necesito orientación", **When** they register,
   **Then** the email says an advisor will help them choose instead of showing a brochure link.
3. **Given** the chosen program has no brochure link, **When** the email is sent, **Then** it omits
   the link without leaving an empty or broken line.
4. **Given** the email service is unavailable, **When** a prospect registers, **Then** the
   registration still succeeds with the same response as usual, the lead has no confirmation time,
   and the failure is logged with the lead's reference only.
5. **Given** a lead whose confirmation failed less than 24 hours ago, **When** the scheduled job
   runs and the email service is back, **Then** the confirmation is sent once and the lead records
   when.
6. **Given** a lead whose confirmation has kept failing for more than 24 hours, **When** the
   scheduled job runs, **Then** it stops trying for that lead.
7. **Given** a staff member adds a prospect by hand (quick-add) or a lead comes from an import,
   **When** it is saved, **Then** no confirmation email is sent.
8. **Given** a prospect who registers again for the same program and cycle (the system reuses
   their lead), **When** a confirmation was already sent for that lead, **Then** no second email
   is sent; **When** none was sent yet, **Then** it is sent, and a failed attempt remains eligible
   for retry for 24 hours after this web registration even if the lead was created earlier or
   originally added by staff.
9. **Given** an allow-list of recipient addresses is configured (as in staging) and the prospect's
   address is not on it, **When** they register, **Then** the email is captured instead of
   delivered, the lead records it as handled, and it is not retried.

---

### User Story 2 - Staff receive a daily digest of leads that need attention (Priority: P1)

Every working morning (Monday to Saturday, from 08:00 Lima time), each UPG staff member receives
one email listing the leads that need attention that day, grouped into three sections:

- **Sin atender**: leads still in *Nuevo* more than 48 hours after they registered
- **Seguimientos para hoy o vencidos**: open leads whose next follow-up date is today or earlier
- **Sin actividad**: open leads with no stage change or note for more than 3 days (and not already
  in the other two sections)

Each line shows the prospect's name, program, stage, how long it has waited (or the follow-up
date), and a link that opens the lead in the staff portal. The email shows how many leads are in
each section.

**Why this priority**: Unattended leads are lost leads. The UPG has one person answering every
prospect, and the digest reminds the team without anyone having to open the portal first.

**Independent Test**: With demo data that contains leads in each situation, run the scheduler by
hand on a weekday after 08:00 and check that each staff member receives exactly one digest with the
right leads in the right sections; run it again the same day and check that nothing more is sent.

**Acceptance Scenarios**:

1. **Given** leads in each of the three situations, **When** the daily digest runs, **Then** each
   recipient gets one email with each lead in exactly one section, with counts per section and a
   portal link per lead.
2. **Given** a lead assigned to a staff member, **When** the digest runs, **Then** the lead appears
   in that person's digest only; **Given** an unassigned lead, **Then** it appears in the digest of
   every member of "Personal UPG". A lead assigned to a Director is treated as unassigned for
   digest delivery.
3. **Given** the digest was already sent today, **When** the scheduled job runs again the same day
   (or is run by hand), **Then** no digest is sent again.
4. **Given** it is Sunday, or before 08:00 Lima time, **When** the scheduled job runs, **Then** no
   digest is sent.
5. **Given** a recipient has no leads needing attention, **When** the digest runs, **Then** that
   person receives no email.
6. **Given** a lead is admitted or not converted, **When** the digest runs, **Then** it never
   appears, whatever its dates.
7. **Given** the scheduled job did not run on a day (for example the hosting platform was down),
   **When** it runs the next day, **Then** only that day's digest is sent, not a backlog.
8. **Given** sending to one recipient fails, **When** the digest runs, **Then** the others still
   receive theirs, the failure is logged without personal data, and a later run that day retries
   only the recipients who did not get it.

---

### User Story 3 - The team runs and checks scheduled work (Priority: P2)

A developer or the TI administrator runs one command, by hand locally or from the single scheduled
job on the hosting platform every 15 minutes. Each run retries pending confirmations and, once a
day, sends the digest. It prints a short summary (how many confirmations retried and sent, whether
the digest ran and to how many recipients) that contains no personal data. A preview option shows
what would be sent without sending anything.

**Why this priority**: It is how the two emails above run in staging and how the team checks them;
the emails themselves carry the value.

**Independent Test**: Run the command twice in a row by hand and check the summaries: the first run
does the work, the second reports nothing to do; run it with the preview option and check that no
email is sent and nothing is recorded.

**Acceptance Scenarios**:

1. **Given** pending confirmations and a digest due, **When** the command runs, **Then** it does
   both and prints counts only.
2. **Given** the preview option, **When** the command runs, **Then** it reports what it would send
   and sends and records nothing.
3. **Given** one part fails (for example the digest), **When** the command runs, **Then** the other
   part still runs, and the command reports the failure and ends with an error status so the
   hosting platform marks the run as failed.

---

### Edge Cases

- A prospect's email address is rejected by the mail server: treated like any failure (logged by
  reference, retried within 24 hours, then dropped).
- A registration whose database transaction is rolled back sends no email.
- Two scheduled runs overlap (a slow run and the next one): no recipient gets the digest twice and
  no prospect gets two confirmations.
- A staff member is inactive or has no email address: they receive no digest; their assigned leads
  are treated as unassigned.
- A lead is assigned to a user outside "Personal UPG": that user receives no digest, and the lead
  is treated as unassigned for digest delivery.
- "Personal UPG" has no active members with an email address: the digest is skipped and a warning
  is logged.
- A lead is reopened (*No convertido* → *En seguimiento*): it can appear in the digest again.
- The follow-up date is in the past by many days: listed as overdue with its date.
- A digest with many leads (for example 200 unattended after a holiday): every lead is listed; the
  email stays readable (sections, counts first).
- Demo leads with placeholder or synthetic addresses (`example.invalid`, `sin-correo.local`) never
  receive emails.
- The prospect's name or message contains HTML or very long text: shown as plain text, never
  interpreted.

## Requirements *(mandatory)*

### Functional Requirements

**Confirmation email**

- **FR-001**: The system MUST send one confirmation email to the prospect's address after a
  successful registration through the public form, only once the registration is saved.
- **FR-002**: The confirmation MUST contain, in Spanish (es-PE): a greeting with the prospect's
  first name, the reference code, the chosen program and its brochure link when it has one (or an
  orientation message), the preferred contact method, the UPG's contact details, and a note that
  the data is handled under Ley N.º 29733 with a link to the privacy page.
- **FR-003**: The system MUST record on the lead the latest web registration requesting an unsent
  confirmation and the time the confirmation was sent or captured. It MUST NOT send a confirmation
  for a lead whose confirmation is already handled.
- **FR-004**: A failure to send MUST NOT change the registration's outcome or response, and MUST
  NOT make the response noticeably slower than the email service's timeout (at most about 5
  seconds).
- **FR-005**: The scheduled job MUST retry failed confirmations for 24 hours after the latest web
  registration requesting an unsent confirmation, including re-registration of an older lead or a
  lead originally added by staff, and stop after that.
- **FR-006**: Confirmations MUST NOT be sent for manual entries (quick-add), imports, synthetic demo
  leads, or placeholder addresses.

**Daily reminder digest**

- **FR-007**: Once per calendar day, Monday to Saturday, at or after 08:00 America/Lima, the system
  MUST send the digest to each recipient who has at least one lead needing attention.
- **FR-008**: The digest MUST include open leads in three sections, each lead in one section only,
  in this priority: *Sin atender* (stage *Nuevo*, created more than 48 h ago), *Seguimientos para
  hoy o vencidos* (next follow-up date on or before today), *Sin actividad* (no stage change or note
  for more than 3 days). Admitted and not-converted leads MUST never appear.
- **FR-009**: Assigned leads MUST go only to their assigned staff member when that person is an
  active member of "Personal UPG" with an email address and does not hold the Director role; all
  other leads MUST go to every such eligible member. The Director does not receive the digest,
  even if also assigned the "Personal UPG" role (they follow the backlog in the portal's dashboard).
- **FR-010**: Each lead line MUST show name, program, stage, waiting time or follow-up date, and a
  link to the lead in the staff portal; each section MUST show its count.
- **FR-011**: The digest MUST be sent at most once per recipient per day, even if the job runs many
  times, runs by hand, or two runs overlap; a recipient whose send failed MUST be retried by later
  runs that same day.
- **FR-012**: Missed days MUST NOT be sent later.
- **FR-013**: The thresholds (48 hours unattended, 3 days without activity, 08:00, working days)
  MUST be configurable without a code change, with these values as defaults.

**Scheduled work**

- **FR-014**: One command MUST run all scheduled work (confirmation retries on every run, the digest
  when due), so the hosting platform needs a single scheduled job every 15 minutes.
- **FR-015**: The command MUST offer a preview that sends and records nothing.
- **FR-016**: The command MUST print and log counts only, and end with an error status if any part
  failed, after running the other parts.

**Email delivery, privacy and safety**

- **FR-017**: All email MUST go through one email component, so the email provider can change by
  configuration only. Locally, email MUST be captured by the development mail catcher; in tests,
  kept in memory.
- **FR-017a**: Delivery MUST be limited by a configurable allow-list of recipient addresses (or
  domains). When the allow-list is set, as in staging, an email to any other address MUST NOT be
  delivered: it is captured (the template name and a reference are logged, without personal data
  or subject text) and treated as handled, so it is not retried. With no allow-list, every address is
  delivered (for a future production). Staging sets the allow-list to the team's and the
  Director's addresses, so demos show real emails without mailing strangers who use the public
  form.
- **FR-018**: Logs MUST NOT contain names, email addresses, phone numbers, DNI or message text;
  failures are identified by the lead's reference code or the staff member's internal ID.
- **FR-019**: Every email MUST have a plain-text version, and user-provided text MUST be escaped,
  never interpreted as HTML.
- **FR-020**: Emails MUST be sent from a configurable UPG sender address and use a configurable
  reply-to address, so replies reach the UPG.

### Key Entities

- **Lead** (existing): gains a nullable latest web confirmation request time. It also uses its
  existing confirmation handling time, stage, creation time, last activity time, next follow-up
  date, assigned staff member and channel of creation (web form, manual, import, synthetic).
- **Digest delivery**: a record that a given staff member received the digest for a given day, used
  to send it at most once per day and to retry only the recipients who did not get it. It holds no
  personal data beyond the staff member's internal ID and the date.
- **Notification settings**: sender and reply-to addresses, the UPG contact details shown in the
  confirmation, the portal's base address for links, and the digest thresholds and schedule.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A prospect who registers through the public form receives the confirmation within 1
  minute in at least 99 % of registrations while the email service is available.
- **SC-002**: After an email-service outage shorter than 24 hours, every affected web registrant
  receives exactly one confirmation within 15 minutes of the service coming back.
- **SC-003**: On every working day, each staff member with leads needing attention receives exactly
  one digest, and it lists 100 % of the leads that match the rules and none that do not (checked
  against the portal's "sin atender" and follow-up views on the same data).
- **SC-004**: Repeated or overlapping scheduled runs never send a second digest to anyone or a
  second confirmation to any prospect after a successful send has been recorded. A process crash
  after SMTP accepts either email but before the database records it can cause a duplicate on retry.
- **SC-005**: A registration's response time is unchanged when the email service is down (beyond the
  bounded wait of FR-004), and no registration fails because of email.
- **SC-006**: A review of the logs produced by a full day of runs finds no personal data.

## Assumptions

- The UPG contact details shown in the confirmation (email, WhatsApp number, office hours) come from
  configuration; demo values are used until the UPG confirms them.
- The email provider for staging is chosen and configured in the staging release feature (005); this
  feature only needs the provider and the allow-list to be configurable.
- Lead assignment is not offered in the portal yet, so in practice every lead is unassigned and every
  "Personal UPG" member receives the full digest. The assignment rule applies as soon as leads are
  assigned.
- Peruvian public holidays are not skipped; the UPG can ignore a holiday's digest.
- The digest replaces nothing in the portal: the dashboard keeps its own "sin atender" and follow-up
  views, computed by the frontend.
- Prospects are not offered an unsubscribe link for the confirmation, because it is a one-time
  transactional email they asked for; promotional email is out of scope.
- WhatsApp or SMS notifications, emails on stage changes, and emails to the Director with reports are
  out of scope.
