# Domain Model

Status: **Baseline v1.1**, dated 2026-11-02 and updated 2026-11-30 after the frontend review
([frontend-alignment.md](../../specs/001-frontend-integration-api/frontend-alignment.md)). Items
marked **[validate]** need confirmation from the Director de Posgrado.

This document fixes the shared domain language and the rules every feature depends on. Field-level
details (types, constraints, indexes) are decided in each feature's `data-model.md` and MUST stay
consistent with this document.

---

## 1. Ubiquitous language

| Spanish (UI) | Code | Definition |
|---|---|---|
| Interesado | `Prospect` | A **person** who showed interest. Identified by normalized email and/or phone. One per real person. |
| Interés / oportunidad | `Lead` | A prospect's interest in **one program (or none yet, "Por definir") in one admission cycle**. **The funnel lives here.** |
| Postulante | — (derived) | A lead whose stage has reached `ENROLLED` (*Inscrito*) or later. |
| Programa | `Program` | Master's or doctoral program offered by UPG FISI. |
| Proceso de admisión | `AdmissionCycle` | Semester admission period (for example "2027-I"), about 4 months long. |
| Canal de captación | `Channel` | Where the prospect came from (fixed list, see §4). |
| Etapa del embudo | `Stage` | The lead's position in the funnel (one Kanban column). |
| Cambio de etapa | `StageTransition` | Append-only record of a stage change. |
| Nota de seguimiento | `FollowUpNote` | Append-only log entry of a contact or comment about a lead. |
| Motivo de no conversión | `LossReason` (TextChoices) | Fixed list of reasons a lead did not convert (§5). |
| Consentimiento | `Prospect.consent_*` fields | Proof of data-processing consent (Ley 29733): timestamp + text version. |
| Responsable | `Lead.assigned_to` | Staff member in charge of following up the lead. |

**Why separate `Prospect` and `Lead`?** The same person may ask about two programs, or return in
the next cycle. Keeping the funnel on `Lead` keeps per-cycle conversion metrics correct, and
keeping one `Prospect` per person makes deduplication and data-protection requests simple.

## 2. Bounded areas

| Area | Responsibility | Django app(s) |
|---|---|---|
| **Capture** | Getting prospects in (public form, manual entry, Excel import), consent, deduplication | `intake`, `leads` (services) |
| **Follow-up (CRM)** | Funnel, stage changes, notes, assignment, reminders | `leads`, `notifications` |
| **Reporting** | Indicators for the Director | `reporting` |
| **Catalogs** | Programs, admission cycles | `catalog` |
| **Access** | Staff users and roles | `accounts` |

## 3. Entity relationships

```mermaid
erDiagram
    PROSPECT ||--o{ LEAD : "has"
    PROGRAM ||--o{ LEAD : "of interest"
    ADMISSION_CYCLE ||--o{ LEAD : "in"
    LEAD ||--o{ STAGE_TRANSITION : "history"
    LEAD ||--o{ FOLLOW_UP_NOTE : "log"
    USER ||--o{ LEAD : "assigned_to"
    USER ||--o{ STAGE_TRANSITION : "actor"
    USER ||--o{ FOLLOW_UP_NOTE : "author"

    PROSPECT {
      uuid id
      string first_name
      string last_name
      string email_normalized "unique-ish, nullable"
      string phone_e164 "nullable"
      string document_type "optional: DNI, CE, PAS"
      string document_number "optional"
      datetime consent_at "data-processing consent, required"
      string consent_text_version "e.g. v1-2026-11"
      string consent_source "web_form | staff | import"
      bool promo_opt_in "separate promotional consent"
      datetime anonymized_at "nullable"
    }
    LEAD {
      uuid pk "internal only"
      string public_id "API id: random, non-sequential, e.g. PG-7K3M9Q"
      string program "nullable: Por definir"
      string stage
      string channel
      string channel_detail "free text / campaign"
      string utm_source_medium_campaign
      string preferred_contact "whatsapp | email | phone"
      text message "optional, max 500"
      datetime follow_up_at "set by staff, cleared at admitted/lost"
      bool possible_duplicate
      datetime first_contacted_at "derived, denormalized"
      datetime last_activity_at "denormalized"
      string created_via "web_form | staff | import"
      datetime confirmation_sent_at "null until the email is sent"
    }
    STAGE_TRANSITION {
      string from_stage
      string to_stage
      string loss_reason "LossReason code, only when to_stage = lost"
      datetime at
      string comment
    }
    FOLLOW_UP_NOTE {
      string kind "whatsapp | call | email | note"
      bool is_system "automatic entries (re-registration, field changes)"
      text body
      datetime at
    }
    PROGRAM {
      string code "mgti, msw, mia, madi, mcs, dis, ddt"
      string name
      string short_name
      string degree "maestria | doctorado | diplomado"
      string area
      text description
      url brochure_url
      bool active
    }
    ADMISSION_CYCLE {
      string code "2027-I"
      date registration_opens
      date registration_closes
      bool is_current
    }
```

**Invariants**

- A `Prospect` has at least one of email or phone.
- There is at most one **open** (non-terminal) `Lead` per (prospect, program, cycle). A lead with
  no program counts as its own program value ("Por definir").
- `Lead.stage` always equals `to_stage` of its latest `StageTransition`. Creating a lead writes
  the initial transition (`from_stage = null`, `to_stage = NEW`).
- `StageTransition` and `FollowUpNote` are **append-only**: no update or delete through the admin
  or API. Corrections are made by adding a new record.
- A `Prospect` cannot be saved without `consent_at` and `consent_text_version`. The consent fields
  are set when the prospect is created and are never edited afterwards. A later change to
  `promo_opt_in` is logged as a `FollowUpNote`.
- Exactly one `AdmissionCycle` has `is_current = True`. New leads default to it.
- The API identifies a lead by `public_id`, a short random code that is also the prospect's
  registration code. Internal UUIDs are never exposed.

**Codes.** Enum member names in code are uppercase (`Stage.FOLLOW_UP`). The **stored and API
values are the lowercase codes** the frontend uses (`"follow_up"`), as recorded in
[frontend-alignment.md §3](../../specs/001-frontend-integration-api/frontend-alignment.md).

## 4. Channels

`Channel` is a fixed enum (Django `TextChoices`), so reports stay comparable over time. Campaign
detail goes into `channel_detail` and the UTM fields.

| Code | Label |
|---|---|
| `facebook` | Facebook |
| `instagram` | Instagram |
| `linkedin` | LinkedIn |
| `tiktok` | TikTok |
| `whatsapp` | WhatsApp |
| `web` | Web |
| `referral` | Referido |

These are the frontend's 7 channels. `email`, `front_desk` or `other` can be added later as a
non-breaking change, because the frontend maps unknown codes to "Web".

On the public form the prospect answers "¿Cómo nos conociste?" (optional). The frontend sends
`web` when it is left blank. UTM fields are accepted if sent (the frontend does not capture them
yet). Staff quick-add always sends a channel.

## 5. Funnel state machine

```mermaid
stateDiagram-v2
    [*] --> NEW : lead created
    NEW --> CONTACTED
    CONTACTED --> FOLLOW_UP
    CONTACTED --> ENROLLED
    FOLLOW_UP --> ENROLLED
    ENROLLED --> EXAM
    EXAM --> INTERVIEW
    INTERVIEW --> ADMITTED
    NEW --> LOST
    CONTACTED --> LOST
    FOLLOW_UP --> LOST
    ENROLLED --> LOST
    EXAM --> LOST
    INTERVIEW --> LOST
    LOST --> FOLLOW_UP : reopen
    ADMITTED --> [*]
```

| Code (API value) | UI label | Meaning | Terminal |
|---|---|---|---|
| `NEW` (`new`) | Nuevo | Registered, nobody has contacted them yet | no |
| `CONTACTED` (`contacted`) | Contactado | First contact made by staff (information/brochure sent) | no |
| `FOLLOW_UP` (`follow_up`) | En seguimiento | Interested, being followed up until they apply | no |
| `ENROLLED` (`enrolled`) | Inscrito (postulante) | Completed the admission application (*inscripción*) | no |
| `EXAM` (`exam`) | Examen | Took or is scheduled for the admission exam | no |
| `INTERVIEW` (`interview`) | Entrevista | In the interview stage | no |
| `ADMITTED` (`admitted`) | Admitido | Admitted to the program (**won**) | yes |
| `LOST` (`lost`) | No convertido | Did not continue (**reason required**) | yes (reopenable) |

**Rules**

1. All transitions go through `leads.services.change_stage()`. Transitions not shown in the
   diagram are rejected with `InvalidTransition`.
2. A transition to `LOST` requires a `LossReason` code. An empty `loss_reason` on any other
   transition means none.
3. `LOST → FOLLOW_UP` (reopen) is allowed and logged. `ADMITTED` is final.
4. **Corrections [validate]:** a staff member can undo their own last transition within 24 hours.
   This writes a new transition back to the previous stage, marked `is_correction = True`.
   Corrections are excluded from funnel metrics. *The field exists from feature 001. The undo
   action waits until the portal offers it.*
5. `Lead.first_contacted_at` is set by the **earlier** of the first transition out of `NEW` and
   the first contact note (kind `whatsapp`, `call` or `email`, not system entries). It is used
   for the
   response-time indicator.
6. **Resolved (2026-11-30):** no forward skipping. Only the transitions in the diagram are
   allowed, which matches the frontend portal.
7. Reaching `ADMITTED` or `LOST` clears `Lead.follow_up_at`.
8. Concurrent moves are serialized with a row lock and validated against the current stage. A
   move that is no longer allowed is rejected (`409 invalid_transition`).

### Loss reasons (`LossReason` enum) [validate]

Loss reasons are a fixed `TextChoices` enum in code, not a database table. Reports stay stable,
and there is no catalog to manage in the MVP. The list matches the frontend's
`MOTIVOS_NO_CONVERSION`, in the same order.

| Code | Label |
|---|---|
| `cost` | Costo del programa |
| `schedule` | Horarios no compatibles |
| `other_university` | Eligió otra universidad |
| `requirements` | No cumple requisitos |
| `postponed` | Postergó para otro proceso |
| `unresponsive` | Dejó de responder |

**[validate] with the Director:** should `failed_exam` ("No aprobó examen") and
`failed_interview` ("No aprobó entrevista") be added for leads lost at the `exam` or `interview`
stage? Each addition is also a one-line frontend change.

Adding or renaming a reason means a code change and a deploy. Codes are never removed once used,
because old transitions still reference them.

## 6. Follow-up rules

Stale lead is **[validate]** defaults (configurable through settings or the admin):

| Rule | Default |
|---|---|
| `NEW` lead not contacted | > 48 h since creation (configurable; matches the portal), flagged as "sin atender" |
| Next follow-up date reached | listed as due/overdue on the dashboard and in the digest |
| Open lead without activity (transition or note) | > 3 days, included in the reminder digest |
| `last_activity_at` updated by | any transition or note |

- The **reminder digest** is sent daily at or after 08:00 America/Lima from Monday to Saturday,
  only to active "Personal UPG" members with an email address who do not hold the Director role.
  Leads assigned to an ineligible user are treated as unassigned and go to every eligible member.
- The **confirmation email** goes to the prospect after public registration. It contains the
  lead reference, the program's brochure link and the UPG contact details. It is sent only to
  prospects who registered through the web form, not to manual entries or imports.
  `Lead.confirmation_requested_at` records the latest web registration requesting an unsent
  confirmation, including re-registration of an older or originally staff-created lead.
  `Lead.confirmation_sent_at` is set when delivery succeeds or is captured by the staging
  allow-list. While it is empty, the scheduler retries for up to 24 hours after that request.
  Failures are logged without personal data.

## 7. Roles and permissions

Implemented with Django Groups and model permissions, plus checks inside services. Staff and the
Director use the frontend portal through the staff API (ADR-0009). The Django admin is for
superusers and catalog management. In the demo-data MVP both roles see the same portal data.
Restricting personal-data exports to the Director is revisited before production.

| Capability | Personal UPG | Director | Superuser (TI) |
|---|:-:|:-:|:-:|
| View prospects/leads, Kanban, history | ✅ | ✅ | ✅ |
| Create prospects/leads manually (quick-add; consent recorded as given to staff) | ✅ | ✅ | ✅ |
| Change stage, add notes, assign | ✅ | ✅ | ✅ |
| Read the current cycle's full lead list (the portal derives its dashboard and "Copiar CSV" from it) | ✅ | ✅ | ✅ |
| IA and analytics pages (feature 002) | ✅ | ✅ | ✅ |
| Manage catalogs (programs, admission cycles) | ❌ | ✅ | ✅ |
| Manage users | ❌ | ❌ | ✅ |
| Run Excel import | ❌ | ❌ | ✅ |
| Anonymize a prospect (ARCO request) | ❌ | ❌ | ✅ |
| Edit/delete transitions, notes, consent fields | ❌ | ❌ | ❌ (append-only) |

## 8. Indicators (Director reports)

All indicators can be filtered by admission cycle, program, channel and date range.

| Indicator | Definition |
|---|---|
| Leads by channel | Count of leads created, grouped by `channel` |
| Funnel by stage | Count of leads that **reached** each stage (based on transitions, corrections excluded) |
| Conversion rate | leads that reached `ENROLLED` ÷ leads created (baseline ≈ 25%) |
| Stage-to-stage conversion | reached(stage n+1) ÷ reached(stage n) |
| First response time | median and p90 of `first_contacted_at − created_at` |
| Loss reasons | Count of `LOST` leads by `loss_reason` code |
| Unattended leads | `NEW` leads past the unattended threshold (see §6) |
| Leads without program | Leads with no program are grouped as "Por definir" in per-program figures |

## 9. Deduplication

On every lead creation (web, manual, import):

1. Normalize the email (lowercase and trim) and the phone (E.164, default region `PE`, using
   the `phonenumbers` library).
2. Look for an existing `Prospect` with the same email **or** phone. If one is found, reuse it and
   update empty fields only. Existing data is never overwritten from the public form.
3. If an **open** lead already exists for the same program and cycle, do not create another one.
   Add an automatic `FollowUpNote` ("Se volvió a registrar vía formulario web") and update
   `last_activity_at`.
4. If the email matches one prospect and the phone matches a different one, reuse the
   **email-matched** prospect and flag the lead `possible_duplicate` for staff review. Normalized
   email and phone are each unique among prospects. A merge tool is deferred until after the
   MVP. *(Changed 2026-11-30 in feature 001's research: R6.)*
