# Feature Specification: Frontend Integration API

**Feature Branch**: `001-frontend-integration-api`

**Created**: 2026-11-30 · **Revised**: 2026-11-30, aligned to the final frontend repo

**Status**: Draft

**Input**: User description: "Review the repo docs, define the characteristics the backend needs, review the deployed frontend (https://posgrado-fisi-crm.vercel.app/), its Figma mockups and the final frontend repo (SebastianAyala201/posgrado-fisi-crm) to understand exactly how this backend must integrate with it, and resolve the decisions and incongruences between the repo baseline and what the frontend needs, with the fewest possible changes to the frontend."

**Companion document**: [frontend-alignment.md](frontend-alignment.md). It records every gap
between the repo baseline and the frontend, the decision for each one, and the exact data
contract the frontend expects. Requirements below cite those decision ids.

## Context

The frontend repo contains two parts:

- a **public landing page** with a registration form ("Solicitar información")
- a **staff portal** for UPG staff and the Director: dashboard, prospect list, Kanban funnel,
  prospect detail, and "IA y Analítica"

It works today on mock data in the browser, and it already contains the client and the
translation layer for a real backend. **Guiding decision: the backend adopts the contract that
this client already speaks.** The only frontend change it relies on is the bot-check widget on
the public form.

The portal computes its dashboard itself from the full list of the current cycle's prospects.
Predictions, model metrics, historical reports and the chat assistant belong to a separate
feature (`002-ia-analytics`).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Prospect registers interest from the public site (Priority: P1)

A person who saw an ad opens the landing page. They pick a program, or "Aún no lo decido;
necesito orientación". They enter their names, email, mobile number and preferred contact method,
optionally say how they heard about UPG, leave a message, and opt in to promotions. They accept
the data-processing authorization, pass the bot check, and submit. They see a thank-you message
with a registration code. The prospect is now stored with consent, channel and program, and
appears in the funnel as *Nuevo*.

**Why this priority**: Capture is the entry point of the whole funnel and the reason the system
exists ("ningún interesado se pierda").

**Independent Test**: Submit the public form, running against the backend. Check that the
prospect exists with consent (time and text version), channel and program, in stage *Nuevo*.
Submit the same email again and check that no second open lead is created and that the visitor
sees the same kind of confirmation.

**Acceptance Scenarios**:

1. **Given** the form is filled with valid data, consent and a valid bot-check token, **When**
   it is submitted, **Then** a prospect and an open lead in *Nuevo* are recorded, with the consent
   time and the current consent text version, and the visitor receives a registration code.
2. **Given** the visitor chose "Aún no lo decido", **When** they submit, **Then** the lead is
   recorded with no program ("Por definir").
3. **Given** the same email or phone already has an open lead for the same program in the
   current cycle, **When** the visitor submits again, **Then** no new lead is created, the
   existing lead gets an automatic note "Se volvió a registrar vía formulario web", and the
   response has the same shape as for a first registration.
4. **Given** consent is not given, **When** the form is submitted, **Then** nothing is stored and
   a Spanish field message is returned.
5. **Given** the bot check fails or cannot be verified, or the visitor exceeds the submission
   rate, **When** they submit, **Then** nothing is stored and they get a Spanish message (and,
   when throttled, when to retry).
6. **Given** the preferred contact method is email, **When** the mobile number is omitted,
   **Then** the registration is accepted. For WhatsApp or phone, a valid Peruvian mobile number
   is required.

---

### User Story 2 - Staff sign in to the portal with their role (Priority: P1)

A UPG staff member or the Director enters their institutional email and password on the portal
sign-in page. The portal receives their display name and role ("Personal UPG" or "Director") and
keeps them signed in for a working shift. When the session expires, the next action sends them
back to the sign-in page.

**Why this priority**: Every staff action must record who did it (constitution II).

**Independent Test**: Sign in with a staff account and a Director account. Check the name and
role returned, and that staff operations work. Check that wrong credentials, repeated failures
and expired sessions are rejected.

**Acceptance Scenarios**:

1. **Given** an active staff account, **When** correct credentials are submitted, **Then** the
   portal receives a credential valid for up to 8 hours, plus the display name and role
   (`personal` or `director`).
2. **Given** wrong credentials, **When** they are submitted, **Then** the message is "Usuario o
   contraseña incorrectos", without revealing whether the account exists.
3. **Given** repeated failed attempts, **When** the limit is reached, **Then** further attempts
   are refused for a period.
4. **Given** an expired or invalid credential, or a deactivated account, **When** any staff
   operation is attempted, **Then** it is refused as not authenticated.

---

### User Story 3 - Staff work the funnel (Priority: P2)

A staff member opens the portal and sees every prospect of the current cycle. The portal uses
this list for the dashboard, the prospect list (search, filters, CSV copy), the Kanban board and
the detail page. For each lead the portal shows contact data, program, channel, preferred contact
method, message, consent proof, full stage history and interaction log. Staff move leads along
the funnel. Moving to *No convertido* requires a loss reason, and a lost lead can be reopened into
*En seguimiento*. Staff also register WhatsApp or phone prospects through quick-add.

**Why this priority**: The funnel is the core of the CRM. It replaces the Excel sheet and one
person's WhatsApp.

**Independent Test**: With seeded leads, sign in as staff, load the list, and move one lead
*Nuevo* → *Contactado* → *En seguimiento* → *Inscrito* → *Examen* → *Entrevista* → *Admitido*.
Move another to *No convertido* with a reason and reopen it. Check that every step is in the
history with actor and time, that disallowed moves are rejected, and that quick-add creates a
lead with duplicate detection.

**Acceptance Scenarios**:

1. **Given** leads in several cycles, **When** a signed-in user requests the lead list, **Then**
   they receive every lead of the current cycle (or of a requested cycle), each with its notes
   and stage history.
2. **Given** a lead in *Nuevo*, **When** staff move it to *Contactado*, **Then** the stage
   changes, the move is appended to the history (actor, time, previous and new stage), the
   first-contact time is set if it was empty, and the updated lead is returned.
3. **Given** a move the funnel does not allow (for example *Nuevo* → *Inscrito*, or anything out
   of *Admitido*), **When** it is requested, **Then** it is rejected with a Spanish message and
   nothing changes.
4. **Given** a move to *No convertido* without a loss reason, **Then** it is rejected and the
   missing field is reported.
5. **Given** a *No convertido* lead, **When** staff reopen it, **Then** it returns to *En
   seguimiento* and the reopening is recorded.
6. **Given** a prospect who wrote by WhatsApp, **When** staff register them through quick-add
   (names, mobile number, optional email, program, required channel), **Then** a lead in *Nuevo*
   is created with the staff member as the source and consent recorded as given to staff.
   Duplicate detection runs, and a placeholder email is stored as "no email".
7. **Given** quick-add data matching an existing prospect with an open lead for the same program
   and cycle, **When** it is submitted, **Then** no second lead is created, and the existing
   lead's code is returned so the portal opens it.
8. **Given** any lead, **When** anyone tries to edit or delete a history entry or note, **Then**
   no such operation exists.

---

### User Story 4 - Staff log interactions and schedule the next follow-up (Priority: P2)

After calling or messaging a prospect, staff log the interaction (WhatsApp, llamada, correo or
nota interna) and set the date of the next follow-up. Pending follow-ups appear on the dashboard
and stand out when overdue.

**Why this priority**: Notes and follow-up dates keep a prospect from being forgotten between
stages, and they feed the response-time indicator.

**Independent Test**: Add each kind of note to a lead and check the order, author and time.
Check that the first contact note sets the first-response time and an internal note does not.
Set a follow-up date and check that it clears when the lead is admitted or lost.

**Acceptance Scenarios**:

1. **Given** an open lead, **When** staff add a note, **Then** it is appended with author and
   time, the last-activity time is updated, and the updated lead is returned.
2. **Given** a lead never contacted, **When** its first contact note (any kind except internal)
   is added, **Then** the first-contact time and the first-response hours are set.
3. **Given** an open lead, **When** staff set, change or clear its follow-up date, **Then** the
   updated lead reflects it.
4. **Given** a lead with a follow-up date, **When** it reaches *Admitido* or *No convertido*,
   **Then** the follow-up date is cleared.
5. **Given** an empty note, or one over the length limit, **When** it is submitted, **Then** it
   is rejected with a Spanish message.

### Edge Cases

- **Email matches one prospect and phone matches another**: the email-matched prospect is reused
  and the lead is flagged as a possible duplicate. Merging is out of scope.
- **Registration after the cycle's close date**: accepted into the current cycle. Staff decide.
- **Program code not in the catalog, or inactive** (other than "orientación"): rejected with a
  field message.
- **Inputs over the limits** (names > 100 characters, message > 500, note > 2,000, request body
  > 10 KB): rejected.
- **Two staff members move the same lead at once**: changes are serialized. The second move is
  checked against the stage left by the first, and is rejected if it is no longer allowed.
- **Bot-check service unreachable**: the registration fails with a Spanish "intenta de nuevo"
  message. It never succeeds without verification.
- **Server waking up after idle time**: the first request may take up to about a minute. The
  registration must still succeed, without the visitor submitting twice.
- **Deactivated staff member's past notes and moves**: they stay attributed to that member.
- **Anonymized prospect (ARCO request)**: their leads stay in the list and counts, with personal
  fields shown as anonymized.

## Requirements *(mandatory)*

### Functional Requirements

**Public registration (Story 1)**

- **FR-001**: The system MUST accept public registrations with the following fields (B1, B8, B9):
  - required: first names, last names, email, program (or "orientación"), consent flag,
    bot-check token
  - required unless the preferred contact method is email: mobile number
  - optional: channel, preferred contact method, message (≤ 500 characters), promotional opt-in
- **FR-002**: The system MUST NOT store a registration unless the consent flag is true. It MUST
  record the consent time itself and the current consent text version (`v1-2026-11`, the version
  the site displays), plus the source (web form). The version is configured on the server, so
  the frontend does not send it. (B2)
- **FR-003**: The system MUST verify the bot-check token server-side before processing a public
  registration, and MUST refuse it if verification fails or cannot complete. (B3, ADR-0006)
- **FR-004**: The system MUST limit public submissions per client (initially 3 per minute and 10
  per hour, adjustable) and tell throttled clients when to retry.
- **FR-005**: The system MUST require a valid Peruvian mobile number unless the preferred contact
  method is email. It MUST accept 9-digit national numbers and normalize all phone numbers, so
  that different formats of one number match.
- **FR-006**: The system MUST record the channel sent by the frontend. When none is sent, it MUST
  record `web`. (B5)
- **FR-007**: The system MUST store "orientación" as a lead with no program ("Por definir"), and
  return no program for it. (B6)
- **FR-008**: The system MUST run duplicate detection on every registration and quick-add:
  - Reuse the prospect matched by normalized email or phone, and never overwrite existing data
    from the public form.
  - If an open lead exists for the same prospect, program and cycle, add an automatic note and
    refresh its activity instead of creating another lead.
  - If the email matches one prospect and the phone another, reuse the prospect matched by email
    and flag the lead as a possible duplicate for staff review.
- **FR-009**: The registration response MUST have the same shape for new and duplicate
  registrations, and contain the lead's identifier. Lead identifiers MUST be short, random and
  non-sequential (for example `PG-7K3M9Q`), so the response reveals nothing about earlier
  registrations. The same code is shown to the prospect as their registration code. (B11)

**Staff access (Story 2)**

- **FR-010**: Staff MUST sign in with email and password. The frontend sends the email in its
  `username` field. They MUST receive a credential, their display name and their role
  (`personal` or `director`). Wrong credentials MUST produce one generic Spanish message. (A2)
- **FR-011**: The staff credential MUST expire 8 hours after sign-in. Deactivated accounts MUST
  be refused even before expiry. (ADR-0010)
- **FR-012**: The system MUST throttle sign-in attempts per client and per account.
- **FR-013**: Every staff operation MUST require a valid credential. Every non-public operation
  MUST be denied by default unless explicitly allowed for the caller's role. Role matrix for this
  feature (the frontend shows the role but does not restrict actions by it):

  | Operation | `personal` | `director` | Authenticated user with no role |
  |---|---|---|---|
  | List leads, change stage, add notes, set follow-up, quick-add | ✅ | ✅ | ❌ 403 |
  | Back-office: programs and admission cycles | ❌ | ✅ | ❌ |
  | Back-office: staff accounts, read-only lead view | ❌ | superusers only | ❌ |

  Director-only reports arrive with feature 002.

**Funnel work (Stories 3, 4)**

- **FR-014**: Signed-in users MUST be able to get every lead of the current cycle, or of a
  requested cycle, in one response (about 1,000 per cycle). Each lead MUST include (A4, C6):
  - identity and contact: identifier, first names, last names, email, phone, program (or none)
  - origin and preferences: channel, preferred contact method, message, promotional opt-in
  - funnel: stage, loss reason, possible-duplicate flag
  - timing: creation time, last-activity time, first-contact time, follow-up date,
    first-response hours
  - consent: time and text version
  - notes (identifier, kind, text, time, author name), newest first
  - stage history (from, to, time, actor name, loss reason), newest first
- **FR-015**: Stage changes MUST follow the funnel state machine in `domain-model.md` §5 exactly,
  with no forward skipping. *No convertido* → *En seguimiento* is the only way back, and
  *Admitido* is final. Every successful change MUST return the updated lead. (C3)
- **FR-016**: Moving to *No convertido* MUST require one of the 6 loss reasons. An empty loss
  reason on any other move MUST be treated as none. (C4)
- **FR-017**: Every stage change MUST be appended to an immutable history with actor, time,
  previous and new stage. Concurrent changes to one lead MUST be serialized, and the lead's
  stage MUST always equal the latest history entry. (C13)
- **FR-018**: Stage history MUST be able to mark an entry as a correction, so that later reports
  can exclude it. The staff "undo last move" action is deferred until the portal offers it.
- **FR-019**: When a registration arrives with a valid staff credential, the system MUST treat it
  as a manual entry (quick-add) (C1):
  - no bot check
  - source: staff
  - consent recorded as given to staff
  - a required channel
  - emails at the placeholder domain `sin-correo.local` treated as absent
  - duplicate detection (FR-008)
- **FR-020**: Staff MUST be able to append notes of kind WhatsApp, call, email or internal (body
  1–2,000 characters). Notes are immutable. Any note updates the lead's last activity, and the
  updated lead is returned. (C5)
- **FR-021**: The first-contact time MUST be the earlier of the first contact note (any kind
  except internal) and the first stage change out of *Nuevo*. First-response hours are measured
  from lead creation. (C6)
- **FR-022**: Staff MUST be able to set, change or clear a lead's follow-up date, and the updated
  lead is returned. The system MUST clear the date when the lead reaches *Admitido* or *No
  convertido*. (C7)

**Catalogs and back-office**

- **FR-023**: The program catalog MUST contain the 7 programs of the site, with the codes `mgti`,
  `msw`, `mia`, `madi`, `mcs`, `dis`, `ddt`. Exactly one admission cycle is current, and new leads
  go into it. (B7)
- **FR-024**: The Director MUST be able to manage programs and admission cycles, and superusers to
  manage staff accounts, in the back-office. (A1)

**Cross-cutting**

- **FR-025**: Field names and value codes MUST match the frontend contract recorded in
  `frontend-alignment.md` §3, so the frontend needs no changes. (B1)
- **FR-026**: Every error MUST use the project's error format: a stable code, a Spanish message
  safe to show to users (the portal displays it), and field messages for validation errors.
- **FR-027**: Personal data MUST NOT appear in logs or error messages.
- **FR-028**: No operation may edit or delete stage history, notes or consent records.
- **FR-029**: Cross-origin access MUST be limited to the frontend's configured origins (production
  site and the team's preview deployments), with the methods and headers the frontend uses. (C14)
- **FR-030**: The contract MUST be published as a machine-readable API description, generated
  from the code, so the frontend team can review it.

### Key Entities

- **Prospect (Interesado)**: one real person. Names, normalized email and/or phone, consent proof
  (time, text version, source: web form, staff or import), promotional opt-in, anonymization
  marker.
- **Lead (Interés)**: one prospect's interest in one program (or none, "Por definir") in one
  admission cycle. Attributes:
  - short random public code
  - stage, channel, preferred contact method, message
  - created via (web form, staff, import), assigned staff member (optional)
  - first-contact time, last-activity time, follow-up date, possible-duplicate flag
- **Stage transition**: an immutable history entry. From and to stage, time, actor, loss reason,
  correction flag.
- **Follow-up note**: an immutable log entry. Kind (WhatsApp, call, email, internal, system),
  text, time, author.
- **Program**: code, name, short name, degree, area, description, brochure link, active.
- **Admission cycle**: for example "2027-I", with registration dates. Exactly one is current.
- **Staff user**: display name, email, role (Personal UPG or Director), active flag.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the frontend pointed at the backend and only the bot-check widget added, every
  portal screen (sign-in, dashboard, list, Kanban, detail) and the public form work end to end
  with no mock data, no console errors and no other frontend code changes.
- **SC-002**: When the server is warm, 95% of valid registrations are confirmed in under 1 second.
  A prospect completes the form in under 2 minutes.
- **SC-003**: 100% of stored prospects have consent proof and a channel, and each lead is in
  exactly one stage. No public registration is stored without a verified bot check.
- **SC-004**: Submitting the same person twice for the same program and cycle never produces two
  open leads. This is verified with email-only, phone-only and both-match cases.
- **SC-005**: A full walkthrough (*Nuevo* → *Admitido*, and *Nuevo* → *No convertido* →
  reopened) shows every move and note in the history with the right actor and time. Every lost
  lead has a reason.
- **SC-006**: A staff member registers a WhatsApp prospect in under 1 minute, and moves a lead to
  its next stage in 2 actions or fewer.
- **SC-007**: The full current-cycle list (1,000 leads with notes and history) loads in under 2
  seconds on a warm server.
- **SC-008**: In contract tests, 100% of unauthenticated calls to staff operations are refused.

## Assumptions

- **Contract**: the frontend's existing client and translation layer (`src/lib/services/`) define
  the contract. The backend adapts to it. The only required frontend change is the bot-check
  widget and token on the public form.
- **Staff UI**: the frontend's portal (ADR-0009). The back-office (Django admin) is for superusers
  and catalogs.
- **Sessions**: one 8-hour credential with no renewal, sent in a request header (ADR-0010). This
  is acceptable because the only environment holds demo data. It is re-evaluated for production.
- **Dashboard**: computed by the portal from the full lead list. Historical and per-cycle reports
  are in feature 002.
- **Loss reasons**: the frontend's 6 reasons. Whether to add "No aprobó examen/entrevista" is
  pending Director validation.
- **Consent text version**: `v1-2026-11`. The text must be approved by the Director before any
  real use.
- **Hosting**: Render (ADR-0011). The free tier's idle spin-down (about one minute to wake) is
  accepted for the demo.
- **Volume**: about 1,000 prospects per semester, a handful of staff users.
- **Out of scope**:
  - in feature 002-ia-analytics: predictions, model metrics, historical reports, chat assistant
  - in feature 003-notifications: confirmation email and reminder digest
  - in later features: Excel import, staging release
  - deferred: CSV export enforced by the server, prospect merge, two-factor authentication,
    WhatsApp or Meta integrations, public catalog endpoints (the frontend does not use them)
- **Foundation** (project skeleton, local environment, CI, health checks, error format, request
  IDs) is a prerequisite, delivered as the foundational phase of this feature's plan.
- **Figma** was only partly reviewed (public thumbnail). The frontend repo is the reference.
