# Data Model: Admission Assistant

**Branch**: `006-admission-assistant` | **Date**: 2026-11-30

Feature 001 owns `catalog.Program` and `catalog.AdmissionCycle`. Feature 006 reads only their
public fields and adds the two durable entities below in `apps.ia`. There is no conversation,
message, answer, IP-address, prospect or lead table for this feature.

## Existing read-only sources

| Entity | Fields used | Rule |
|---|---|---|
| `Program` | `code`, `name`, `degree`, `area`, `description`, `active` | Include active programs only. Catalog changes appear in later answers. |
| `AdmissionCycle` | `code`, `registration_opens`, `registration_closes`, `is_current` | Use the current cycle's catalog dates. An absent cycle yields the safe “dates forthcoming” answer; dates from a demo seed must be labeled as demo. |

The 001 seed creates a demo `2027-I` cycle but its model has no provenance field. The assistant
uses an explicit `ASSISTANT_DEMO_CYCLE_CODES` setting (initially `2027-I`) to label those dates as
demo. For any other cycle, the assistant may present dates as official only when an approved
`schedule` fact has structured `cycle_code`, `registration_opens` and `registration_closes`
fields matching the catalog cycle exactly, plus an official source URL and review date. Unmatched
schedule facts are excluded from the public snapshot. Without a matching fact, verified dates are
not available. A catalog date edit invalidates the match immediately; a Director must review and
approve the updated schedule fact before the dates appear as official again.

## `AdmissionFact`

One concise, approved public admission fact. Director staff edit it in Django admin. A fixed
set of topic keys supports the FAQ and a small bounded LLM prompt.

| Field | Type | Rule |
|---|---|---|
| `id` | bigint primary key | Internal only; never exposed in chat responses. |
| `topic` | enum/text | `requirements`, `modality`, `schedule`, `cost_policy`, `admission_steps`, `other`. |
| `title` | string ≤ 120 | Public heading for review. |
| `body` | text ≤ 2,000 | Approved public wording; no personal data or unsupported prices. |
| `source_url` | URL | Official UPG/UNMSM source. |
| `source_title` | string ≤ 200 | Human-readable publication name. |
| `source_checked_at` | date | Date a reviewer checked the source. |
| `cycle_code` | string ≤ 10/null | Required only for a cycle-specific `schedule` fact. |
| `registration_opens`, `registration_closes` | date/null | Both required with `cycle_code`; must exactly match the catalog before public use. |
| `approved_at` | datetime/null | Null means excluded from answers. |
| `approved_by` | FK to staff `User`/null | Director or superuser who approved; not sent to Gemini. |
| `active` | bool | Disabled rows are excluded. |
| `created_at`, `updated_at` | datetime | Audit timestamps. |

Constraints: `body` must be non-empty when approved; `source_url` is required; only Director or
superuser can approve or edit. `ia.selectors.public_knowledge()` reads active approved rows,
enforces a bounded total prompt size, and combines them with catalog facts. Revoking approval or
changing a fact takes effect on the next request. Admin edits call an `ia.services` validation
service; the API has no fact-management endpoint in this feature.

## `AssistantUsage`

One row per UTC calendar month for Gemini across all configured models; no visitor content.

| Field | Type | Rule |
|---|---|---|
| `month` | date | First day of UTC month; unique with provider. |
| `provider` | string | `gemini`. |
| `reserved_usd` | decimal(12,6) | Outstanding or conservatively retained reservations. |
| `spent_usd` | decimal(12,6) | Measured settled cost; non-negative. |
| `llm_count`, `faq_count` | integer | Aggregate sources, no message content. |
| `error_count`, `timeout_count` | integer | Aggregate error categories. |
| `cap_reached_at` | datetime/null | Read-only admin indicator. |
| `updated_at` | datetime | Operational timestamp. |

The invariant is `spent_usd + reserved_usd ≤ monthly_cap_usd` across every Gemini model used
that month. Reservation uses a short
`select_for_update()` transaction before the network call. Successful measured responses move
their reservation into `spent_usd`; unknown usage leaves the full reserved amount in place.
The cap is configured in environment, initially US$5. On a new UTC month a new row is used.

## Ephemeral request objects and state

| Object | Fields | Lifecycle |
|---|---|---|
| `Conversation` | 1–20 ordered `{role, content}` messages; roles `user` or `assistant`; final role `user`; content 1–500 characters for `user`, 1–1,500 for `assistant`; whole request ≤48 KiB | Request memory only; never persisted. |
| `AssistantAnswer` | `respuesta`, `fuente` (`llm` or `faq`) | Response memory only; never persisted. |
| `PublicKnowledge` | active program names/descriptions, verified current-cycle dates, approved fact bodies | Rebuilt from database on each request; bounded; not a transcript. |
| Throttle counter | HMAC of trusted IP plus minute/hour window and count | Shared database cache, expires after window; no raw IP or message text. |

State sequence: validate → throttle → build public knowledge → deterministic FAQ candidate →
if paid Gemini enabled and budget available, redact and reserve → call Gemini → validate and
settle → return `llm` or `faq`. A failed cache check returns a safe 503 without a Gemini call.
