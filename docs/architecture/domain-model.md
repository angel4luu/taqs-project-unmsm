# Domain Model

Status: **Baseline v1 (proposed)**, dated 2026-11-02. Items marked **[validate]** need
confirmation from the Director de Posgrado.

This document fixes the shared domain language and the rules every feature depends on. Field-level
details (types, constraints, indexes) are decided in each feature's `data-model.md` and MUST stay
consistent with this document.

---

## 1. Ubiquitous language

| Spanish (UI) | Code | Definition |
|---|---|---|
| Interesado | `Prospect` | A **person** who showed interest. Identified by normalized email and/or phone. One per real person. |
| Interés / oportunidad | `Lead` | A prospect's interest in **one program in one admission cycle**. **The funnel lives here.** |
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
      string consent_text_version "e.g. 2026-11-v1"
      string consent_source "web_form | staff | import"
      bool promo_opt_in "separate promotional consent"
      datetime anonymized_at "nullable"
    }
    LEAD {
      uuid id
      string public_reference "e.g. PG-2027I-000123"
      string stage
      string channel
      string channel_detail "free text / campaign"
      string utm_source_medium_campaign
      datetime first_contacted_at "derived, denormalized"
      datetime last_activity_at "denormalized"
      string created_via "web_form | staff | import"
      datetime confirmation_sent_at "null until the email is sent"
    }
    STAGE_TRANSITION {
      string from_stage
      string to_stage
      string loss_reason "LossReason code, only when to_stage = LOST"
      datetime at
      string comment
    }
    FOLLOW_UP_NOTE {
      string kind "call | whatsapp | email | in_person | comment"
      text body
      datetime at
    }
    PROGRAM {
      string code
      string name
      string degree "maestria | doctorado | diplomado"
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
- There is at most one **open** (non-terminal) `Lead` per (prospect, program, cycle).
- `Lead.stage` always equals `to_stage` of its latest `StageTransition`. Creating a lead writes
  the initial transition (`from_stage = null`, `to_stage = NEW`).
- `StageTransition` and `FollowUpNote` are **append-only**: no update or delete through the admin
  or API. Corrections are made by adding a new record.
- A `Prospect` cannot be saved without `consent_at` and `consent_text_version`. The consent fields
  are set when the prospect is created and are never edited afterwards. A later change to
  `promo_opt_in` is logged as a `FollowUpNote`.
- Exactly one `AdmissionCycle` has `is_current = True`. New leads default to it.

## 4. Channels

`Channel` is a fixed enum (Django `TextChoices`), so reports stay comparable over time. Campaign
detail goes into `channel_detail` and the UTM fields.

| Code | Label |
|---|---|
| `FACEBOOK` | Facebook |
| `INSTAGRAM` | Instagram |
| `LINKEDIN` | LinkedIn |
| `TIKTOK` | TikTok |
| `WHATSAPP` | WhatsApp |
| `WEBSITE` | Web institucional |
| `EMAIL` | Correo electrónico |
| `FRONT_DESK` | Mesa de atención UPG |
| `REFERRAL` | Recomendación |
| `OTHER` | Otro |

On the public form the prospect answers "¿Cómo te enteraste?". UTM parameters from the ad link are
captured automatically by the frontend and sent with the form.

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

| Code | UI label | Meaning | Terminal |
|---|---|---|---|
| `NEW` | Nuevo | Registered, nobody has contacted them yet | no |
| `CONTACTED` | Contactado | First contact made by staff (information/brochure sent) | no |
| `FOLLOW_UP` | En seguimiento | Interested, being followed up until they apply | no |
| `ENROLLED` | Inscrito (postulante) | Completed the admission application (*inscripción*) | no |
| `EXAM` | Examen | Took or is scheduled for the admission exam | no |
| `INTERVIEW` | Entrevista | In the interview stage | no |
| `ADMITTED` | Admitido | Admitted to the program (**won**) | yes |
| `LOST` | No convertido | Did not continue (**reason required**) | yes (reopenable) |

**Rules**

1. All transitions go through `leads.services.change_stage()`. Transitions not shown in the
   diagram are rejected with `InvalidTransition`.
2. A transition to `LOST` requires a `LossReason` code. `OTHER` also requires a comment.
3. `LOST → FOLLOW_UP` (reopen) is allowed and logged. `ADMITTED` is final.
4. **Corrections [validate]:** a staff member can undo their own last transition within 24 hours.
   This writes a new transition back to the previous stage, marked `is_correction = True`.
   Corrections are excluded from funnel metrics.
5. The first transition out of `NEW` sets `Lead.first_contacted_at`, which is used for the
   response-time indicator.
6. Skipping stages forward (for example `NEW → ENROLLED`, a prospect who applies directly) is
   **[validate]**. Proposed: allow it, recording the skipped stages as not reached.

### Loss reasons (`LossReason` enum) [validate]

Loss reasons are a fixed `TextChoices` enum in code, not a database table. Reports stay stable,
and there is no catalog to manage in the MVP.

| Code | Label | Requires comment |
|---|---|---|
| `PRICE` | Costo / precio | no |
| `SCHEDULE_MODALITY` | Horario o modalidad no le conviene | no |
| `CHOSE_COMPETITOR` | Eligió otra universidad | no |
| `REQUIREMENTS` | No cumple requisitos | no |
| `PERSONAL` | Motivos personales / laborales | no |
| `NO_RESPONSE` | No responde / no contactable | no |
| `POSTPONED` | Postergó a otro proceso | no |
| `FAILED_EXAM` | No aprobó examen | no |
| `FAILED_INTERVIEW` | No aprobó entrevista | no |
| `OTHER` | Otro | **yes** |

Adding or renaming a reason means a code change and a deploy. Codes are never removed once used,
because old transitions still reference them.

## 6. Follow-up rules

Stale lead is **[validate]** defaults (configurable through settings or the admin):

| Rule | Default |
|---|---|
| `NEW` lead not contacted | > 24 h since creation, flagged as "sin atender" |
| Open lead without activity (transition or note) | > 3 days, included in the reminder digest |
| `last_activity_at` updated by | any transition or note |

- The **reminder digest** is sent daily at 08:00 America/Lima from Monday to Saturday, to each
  assigned staff member. Unassigned leads go to everyone in "Personal UPG".
- The **confirmation email** goes to the prospect after public registration. It contains the
  lead reference, the program's brochure link and the UPG contact details. It is sent only to
  prospects who registered through the web form, not to manual entries or imports.
  `Lead.confirmation_sent_at` is set on success. While it is empty, the retry job tries again for
  up to 24 hours after registration. Failures are logged without personal data.

## 7. Roles and permissions

Implemented with Django Groups and model permissions, plus checks inside services.

| Capability | Personal UPG | Director | Superuser (TI) |
|---|:-:|:-:|:-:|
| View prospects/leads, Kanban, history | ✅ | ✅ | ✅ |
| Create prospects/leads manually | ✅ | ✅ | ✅ |
| Change stage, add notes, assign | ✅ | ✅ | ✅ |
| View reports, export CSV | ❌ **[validate]** | ✅ | ✅ |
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
| Unattended leads | Open leads that are currently stale (see §6) |

## 9. Deduplication

On every lead creation (web, manual, import):

1. Normalize the email (lowercase and trim) and the phone (E.164, default region `PE`, using
   the `phonenumbers` library).
2. Look for an existing `Prospect` with the same email **or** phone. If one is found, reuse it and
   update empty fields only. Existing data is never overwritten from the public form.
3. If an **open** lead already exists for the same program and cycle, do not create another one.
   Add an automatic `FollowUpNote` ("Se volvió a registrar vía formulario web") and update
   `last_activity_at`.
4. If the email matches one prospect and the phone matches a different one, create a new prospect
   and flag a possible duplicate for staff review. **[validate]**: a merge tool is deferred
   after the MVP.
