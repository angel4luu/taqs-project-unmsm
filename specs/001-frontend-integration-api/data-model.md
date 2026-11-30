# Data Model: Frontend Integration API (001)

**Date**: 2026-11-30 · Consistent with `docs/architecture/domain-model.md` v1.1 · Decisions in
[research.md](research.md) (R-numbers)

Conventions:

- All tables have `created_at` and `updated_at` (UTC), from `core.TimeStampedModel`.
- Primary keys are UUIDs and never leave the server. The API uses codes and `public_id`.
- Enum member names are uppercase in code; stored and API values are the lowercase codes.

---

## Enums (`TextChoices`)

| Enum | App | Values (stored = API) | Spanish labels |
|---|---|---|---|
| `Stage` | leads | `new, contacted, follow_up, enrolled, exam, interview, admitted, lost` | Nuevo, Contactado, En seguimiento, Inscrito, Examen, Entrevista, Admitido, No convertido |
| `Channel` | leads | `facebook, instagram, linkedin, tiktok, whatsapp, web, referral` | Facebook, Instagram, LinkedIn, TikTok, WhatsApp, Web, Referido |
| `ContactMethod` | leads | `whatsapp, email, phone` | WhatsApp, Correo, Llamada |
| `NoteKind` | leads | `whatsapp, call, email, note` | WhatsApp, Llamada, Correo, Nota interna |
| `LossReason` | leads | `cost, schedule, other_university, requirements, postponed, unresponsive` | Costo del programa, Horarios no compatibles, Eligió otra universidad, No cumple requisitos, Postergó para otro proceso, Dejó de responder |
| `ConsentSource` | leads | `web_form, staff, import` | Formulario web, Personal UPG, Importación |
| `CreatedVia` | leads | `web_form, staff, import` | (same) |
| `Degree` | catalog | `maestria, doctorado, diplomado` | Maestría, Doctorado, Diplomado |

## accounts

### User (`accounts.User`, extends `AbstractUser`)

| Field | Type | Rules |
|---|---|---|
| `email` | email, **unique** (case-insensitive, stored lowercase) | `USERNAME_FIELD`. Required. |
| `display_name` | str ≤ 100 | Required. Shown as `name` at login and as author or actor in history. |
| `is_active`, `is_superuser`, `groups` | Django | Roles: groups `Director` and `Personal UPG` |

- `username` stays (Django default) but is not used for login. It is set equal to the email.
- **Derived role** (R3): `director` if the user is a superuser or in `Director`; `personal` if
  in `Personal UPG`. Otherwise the user cannot use the API.

## catalog

### Program

| Field | Type | Rules |
|---|---|---|
| `code` | slug ≤ 20, **unique** | Seeded: `mgti, msw, mia, madi, mcs, dis, ddt`. `orientacion` is reserved and never stored. |
| `name` | str ≤ 200 | e.g. "Maestría en Inteligencia Artificial" |
| `short_name` | str ≤ 80 | e.g. "Inteligencia Artificial" |
| `degree` | `Degree` | |
| `area` | str ≤ 50 | |
| `description` | text | |
| `brochure_url` | URL, blank | |
| `active` | bool, default true | Inactive programs reject new registrations (FR edge case). |

### AdmissionCycle

| Field | Type | Rules |
|---|---|---|
| `code` | str ≤ 10, **unique** | e.g. `2027-I` |
| `registration_opens`, `registration_closes` | date | opens ≤ closes |
| `is_current` | bool | Partial unique constraint `is_current = true`, so at most one cycle is current. `catalog.services.set_current_cycle()` keeps exactly one. |

## leads

### Prospect

| Field | Type | Rules |
|---|---|---|
| `first_name`, `last_name` | str ≤ 100 | Required, trimmed, at least 2 characters |
| `email_normalized` | str ≤ 254, null | Lowercase and trimmed. **Unique where not null.** |
| `phone_e164` | str ≤ 16, null | Valid PE mobile number in E.164. **Unique where not null.** |
| `consent_at` | datetime | Required. Set by the server. Never updated. |
| `consent_text_version` | str ≤ 20 | Required. `settings.CONSENT_TEXT_VERSION` (`v1-2026-11`). |
| `consent_source` | `ConsentSource` | Required |
| `promo_opt_in` | bool | Default false. A later change is logged as a system note. |
| `anonymized_at` | datetime, null | Display only in 001. Personal fields show "Anonimizado" when set. |

- Check constraint: `email_normalized IS NOT NULL OR phone_e164 IS NOT NULL`.
- Never deleted through the API or the admin.

### Lead

| Field | Type | Rules |
|---|---|---|
| `public_id` | str 9, **unique** | `PG-XXXXXX` (R5). The API `id`. |
| `prospect` | FK → Prospect (PROTECT) | |
| `program` | FK → Program, **null** (PROTECT) | Null means "Por definir" (`orientacion`) |
| `cycle` | FK → AdmissionCycle (PROTECT) | Defaults to the current cycle |
| `stage` | `Stage`, default `new` | Changed **only** by `change_stage()` |
| `loss_reason` | `LossReason`, null | Set only while `stage = lost` |
| `channel` | `Channel` | Required (`web` when blank on the public form) |
| `channel_detail` | str ≤ 200, blank | |
| `utm_source`, `utm_medium`, `utm_campaign` | str ≤ 100, blank | Optional |
| `preferred_contact` | `ContactMethod`, default `whatsapp` | |
| `message` | text ≤ 500, blank | |
| `created_via` | `CreatedVia` | |
| `created_by` | FK → User, null | Set for staff quick-add |
| `assigned_to` | FK → User, null | Not exposed in 001 |
| `first_contacted_at` | datetime, null | R10 rule. Set once. |
| `last_activity_at` | datetime | Set at creation, then on every transition or note |
| `follow_up_at` | datetime, null | Cleared at `admitted` or `lost` |
| `possible_duplicate` | bool, default false | Split-match flag (R6) |
| `confirmation_sent_at` | datetime, null | Used by feature 003 (created now to avoid an extra migration) |

Constraints:

- **One open lead** per (prospect, program, cycle): `UniqueConstraint(prospect, program, cycle,
  condition = ~Q(stage__in=[admitted, lost]), nulls_distinct=False)`.
- Check: `(stage = 'lost') = (loss_reason IS NOT NULL)`.
- Indexes: `(cycle, created_at)` for the list query.

Derived (serializer only): `first_response_hours = round((first_contacted_at − created_at) /
1 h, 1)`, or null.

### StageTransition (append-only)

| Field | Type | Rules |
|---|---|---|
| `lead` | FK → Lead (PROTECT), `related_name="transitions"` | |
| `from_stage` | `Stage`, null | Null only for the creation entry |
| `to_stage` | `Stage` | |
| `loss_reason` | `LossReason`, null | Required when `to_stage = lost` |
| `actor` | FK → User, null | Null means a system action |
| `actor_label` | str ≤ 100 | Snapshot: the user's `display_name`, "Formulario web" or "Importación". This keeps names stable if a user is renamed. |
| `is_correction` | bool, default false | FR-018 (excluded from future metrics) |
| `created_at` | datetime | The API's `created_at` |

- No update or delete. The model's `save()` refuses updates, the admin is read-only, and no API
  route exists.
- Invariant: `lead.stage == latest(transitions).to_stage`. A service test enforces it.

### FollowUpNote (append-only)

| Field | Type | Rules |
|---|---|---|
| `lead` | FK → Lead (PROTECT), `related_name="notes"` | |
| `kind` | `NoteKind` | |
| `is_system` | bool, default false | Automatic entries (re-registration, opt-in or program changes) |
| `body` | text 1–2,000 characters | Trimmed |
| `author` | FK → User, null | Null when `is_system` (or a public re-registration) |
| `author_label` | str ≤ 100 | Snapshot: `display_name` or "Sistema" |
| `created_at` | datetime | |

## State machine (`leads.domain.TRANSITIONS`)

```text
new        → contacted, lost
contacted  → follow_up, enrolled, lost
follow_up  → enrolled, lost
enrolled   → exam, lost
exam       → interview, lost
interview  → admitted, lost
admitted   → (none)
lost       → follow_up   (reopen; loss_reason cleared)
```

Side effects of `change_stage` (R7):

- append a transition
- set `first_contacted_at` on the first move out of `new` (if still null)
- clear `follow_up_at` at `admitted` or `lost`
- set or clear `loss_reason`
- update `last_activity_at`

## Service and selector surface (no bodies; for tasks)

| Function | App | Used by |
|---|---|---|
| `register_lead(data, *, source, actor=None) -> RegistrationResult(lead, created)` | leads.services | registration view (public and quick-add), `seed_demo_data` |
| `change_stage(public_id, to_stage, *, actor, loss_reason=None) -> Lead` | leads.services | stage view, seed |
| `add_note(public_id, kind, body, *, actor) -> Lead` | leads.services | notes view, register_lead (system notes), seed |
| `set_follow_up(public_id, when, *, actor) -> Lead` | leads.services | PATCH view |
| `normalize_email(str) / normalize_phone(str) -> str or None` | leads.normalization | services, serializers |
| `leads_for_cycle(cycle_code=None) -> QuerySet` | leads.selectors | list view, mutation responses |
| `get_lead(public_id) -> Lead` | leads.selectors | mutation responses |
| `set_current_cycle(cycle)` | catalog.services | admin |
| `role_for(user) -> "director" or "personal" or None` | accounts.services | login, permissions |
| `verify_turnstile(token, ip) -> bool` | intake.turnstile | registration view |

## Validation rules (from the spec)

| Rule | Where | Error |
|---|---|---|
| first and last names 2–100 characters | serializer | `validation_error` · "Escribe tus nombres" / "Escribe tus apellidos" |
| email valid; required for anonymous registrations | serializer | "Revisa tu correo" |
| phone: valid PE mobile number; required unless `preferred_contact = email` (anonymous) or always required for staff quick-add | serializer + normalization | "Celular de 9 dígitos que empiece con 9" |
| `program` ∈ active codes ∪ {`orientacion`} | serializer | "Elige un programa o la opción de orientación" |
| `channel` ∈ `Channel` (default `web`, anonymous only) | serializer | "Canal no válido" |
| `message` ≤ 500 | serializer | "El mensaje no puede superar 500 caracteres" |
| `consent` must be true | serializer | "Debes aceptar el tratamiento de tus datos personales." |
| `turnstile_token` present and valid (anonymous) | view → verifier | `captcha_failed` |
| `stage` ∈ `Stage`; transition allowed | service | `invalid_transition` (409) |
| `loss_reason` required for `lost` | service | `validation_error` · "Indica el motivo de no conversión" |
| note `kind` ∈ `NoteKind`, `body` 1–2,000 characters | serializer | `validation_error` |
| `follow_up_at` ISO datetime or null | serializer | `validation_error` |
