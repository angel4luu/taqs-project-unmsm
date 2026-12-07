# Tasks: Admission Assistant

**Input**: `specs/006-admission-assistant/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/openapi.yaml`, `quickstart.md`).

**Prerequisite**: Phase 0 runs independently with Python 3 and an official-source snapshot. Phase 1 onward requires feature 001's Django foundation, catalog, PostgreSQL test setup, error envelope, database cache and OpenAPI generation. Do not duplicate 001 in 006.

**Tests**: Write Phase 0 contract and grounding tests before the preview implementation. For the Django integration, constitution III requires domain-rule tests first; every API endpoint needs contract tests for success, validation and access behavior on PostgreSQL.

**Format**: `[P]` means the task may run in parallel with neighboring tasks because it edits different files and has no unfinished dependency. `[US1]`, `[US2]` and `[US3]` map to the three P1 stories in `spec.md`. All paths are relative to the repository root.

## Phase 0: Independent admission assistant preview (no feature 001 dependency)

**Purpose**: Let the feature 006 owner demonstrate the widget contract and official-source answers locally while feature 001 is built in parallel. This localhost preview has FAQ answers and optional Gemini responses grounded in the official-source snapshot; public release remains gated by the later phases.

- [X] T001 [US1] Extract concise, dated admission facts and the seven FISI programs from official UNMSM program, requirements and guide pages into `prototype/admission_assistant/official_snapshot.json`; keep source URL and check date per fact, omit unverified fees and current registration dates.
- [X] T002 [US1] Write `prototype/admission_assistant/test_preview.py` contract and grounding tests for the exact `{messages}` → `{respuesta, fuente}` response, listed programs, requirements, modality, admission steps, unknown dates/fees, follow-up context, invalid roles/lengths and no request text logging; observe failures before T003–T005.
- [X] T003 [US1] Implement `prototype/admission_assistant/answers.py` to answer from the snapshot in Spanish, cap answers at 120 words, end with the form invitation, and decline facts absent from the snapshot.
- [X] T004 [US1] Implement `prototype/admission_assistant/server.py` using Python's standard-library HTTP server, bound to `127.0.0.1`, with `POST /api/v1/ia/chat/`, the widget response shape and Spanish validation errors; no Django or feature 001 imports.
- [X] T005 [US3] Bound request size, message length and conversation length in the preview, disable request-body logging and transcript storage, and keep the preview localhost-only. Gemini is disabled by default; optional key mode answers supported admission questions using the official-source snapshot, redacts common personal identifiers, limits calls to 20 per server run and falls back to FAQ for unsupported topics or provider failure.
- [X] T006 [US1] Run the standalone tests and a local HTTP smoke request; record exact commands and preview limitations in `specs/006-admission-assistant/quickstart.md`.
- [X] T007 [US1] Document in `specs/006-admission-assistant/frontend-alignment.md` how the preview snapshot and tests map to the later Django `AdmissionFact`, catalog selectors and API contract; keep the Django integration tasks intact.

**Checkpoint**: A localhost-only FAQ API demonstrates the admission assistant before feature 001 exists. Optional grounded Gemini mode can illustrate `fuente: llm`; it does not replace the production Django implementation.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Connect feature 006 to feature 001's foundation, keeping Gemini disabled.

- [X] T008 Verify feature 001 provides `apps/catalog/models.py`, `apps/core/exceptions.py`, `config/settings/base.py`, `config/urls.py`, PostgreSQL pytest configuration and the database cache; record any missing prerequisite in `specs/006-admission-assistant/quickstart.md` before implementing 006. **Result (re-run 2026-12-06):** foundation present on `main` after 001's PR #1; recorded in quickstart. T009–T057 unblocked.
- [X] T009 Create the Django `apps/ia/` app package and register it in `config/settings/base.py`; keep the app import boundary at `catalog` and `core`, with no `leads` import.
- [X] T010 [P] Add disabled-by-default `GEMINI_API_KEY`, `ASSISTANT_GEMINI_ENABLED`, `ASSISTANT_GEMINI_APPROVED`, `ASSISTANT_GEMINI_MODEL=gemini-3.5-flash-lite`, `ASSISTANT_DEMO_CYCLE_CODES=2027-I`, 8-second timeout, US$5 UTC-month cap and conservative token-price settings in `config/settings/base.py` and `.env.example`; both enable/approval flags must be true for real calls and no key may be committed.
- [X] T011 [P] Add the planned `ia` file layout (`models.py`, `selectors.py`, `services.py`, `faq.py`, `redaction.py`, `providers.py`, `throttles.py`, `admin.py`, `api/`, `tests/`) under `apps/ia/`, without application behavior.

**Checkpoint**: Django can load the empty app with provider calls disabled.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Wire the shared public route and test seams before user-story behavior.

- [X] T012 Add `apps/ia/api/urls.py` and a temporary disabled stub in `apps/ia/api/views.py`, then include `/api/v1/ia/chat/` in `config/urls.py` using the existing 001 Spanish error envelope and request-ID middleware; the project must still import before US1 implementation.
- [X] T013 [P] Add a replaceable Gemini adapter interface and deterministic fake in `apps/ia/providers.py` and `apps/ia/tests/fakes.py`; the real adapter must remain unreachable unless `ASSISTANT_GEMINI_ENABLED` and the paid-project release gate are explicitly satisfied.
- [X] T014 [P] Add `apps/ia/tests/conftest.py` fixtures for active/inactive programs, a current/no-current cycle, Director and staff accounts, approved/unapproved admission facts, and a fake Gemini response, reusing 001's `apps/accounts/tests/factories.py` and `apps/catalog/tests/factories.py` instead of new user or catalog factories; tests must use PostgreSQL and no live provider key. **Note:** the `admission_fact` fixture imports `AdmissionFact` lazily, so it works once T020 adds the model.
- [X] T014a Raise 001's body-size limit for the chat route only: extend `BodySizeLimitMiddleware` in `apps/core/middleware.py` with a `BODY_SIZE_LIMIT_OVERRIDES` setting (`{"/api/v1/ia/chat/": 49152}` in `config/settings/base.py`), keeping 10,240 bytes for every other `/api/` path; add a test in `apps/core/tests/test_request_id.py` (where 001 tests the limit) for both paths and keep 001's tests green. Done here so long legal conversations work from US1 on.
- [X] T015 Add a generated-schema inclusion check for `specs/006-admission-assistant/contracts/openapi.yaml` in `tests/contract/test_assistant_schema.py`, following feature 001's `openapi-core` contract test pattern. **Note:** adding `service_unavailable` (503) to the shared error codes also adds it to the 001 contract's `ErrorEnvelope` enum (an additive change).

**Checkpoint**: The route skeleton and fake provider are available; story tests can be written. No live Gemini call is possible.

## Phase 3: User Story 1 — A visitor gets a grounded answer (Priority: P1) 🎯 First functional increment

**Goal**: A public question receives a short Spanish answer about official UPG admission information, with conversation context and a form invitation.

**Independent Test**: With approved facts and a fake Gemini provider, questions about programs, requirements, dates, modality, schedules, costs policy and admission steps return `200 {respuesta, fuente: llm}`; a follow-up uses earlier turns; unknown/off-topic questions decline to invent facts. Catalog edits affect the next request.

### Tests for User Story 1 — write and observe failure first

- [X] T016 [P] [US1] Write `apps/ia/tests/test_facts.py` tests for `AdmissionFact` field constraints, Director-only edits/approval, active and approved filtering, and immediate effect of edits; run them red before T020–T023.
- [X] T017 [P] [US1] Write `apps/ia/tests/test_public_knowledge.py` tests for active programs, absent cycle, configured demo-cycle labels, exact code/open/close match against an approved official `schedule` fact, invalidation after catalog date edits, and bounded prompt size; run them red before T023.
- [X] T018 [P] [US1] Write `apps/ia/tests/test_provider.py` tests for Gemini `generateContent` payload, `user`→`user` and `assistant`→`model` role mapping, context order, `x-goog-api-key` header, bounded output, no tools/search, 8-second timeout and token-usage parsing using a fake HTTP transport; run them red before T024.
- [X] T019 [P] [US1] Write `apps/ia/tests/test_chat_api.py` and `tests/contract/test_assistant_chat.py` tests for anonymous `200` exact `{respuesta, fuente}` shape, Spanish answer, ≤120 words, form invitation, follow-up context, unknown facts and off-topic refusal; run them red before T025–T028.

### Implementation for User Story 1

- [X] T020 [US1] Define `AdmissionFact` in `apps/ia/models.py` and migration `apps/ia/migrations/0001_initial.py`: bigint internal `id`; `topic` enum `requirements|modality|schedule|cost_policy|admission_steps|other`; `title` string ≤120; `body` text ≤2,000 and non-empty when approved; required official `source_url`; `source_title` string ≤200; required `source_checked_at` date; optional `cycle_code` string ≤10 and `registration_opens`/`registration_closes` dates, all three required together for a cycle-specific `schedule` fact; nullable `approved_at` and `approved_by` FK to staff `User`; `active` bool; `created_at` and `updated_at` timestamps.
- [X] T021 [US1] Add `ia.services.save_admission_fact` and `approve_admission_fact` in `apps/ia/services.py`, enforcing official source URL, non-empty approved body and Director/superuser-only approval; block unapproved or inactive facts from the public snapshot.
- [X] T022 [US1] Register `AdmissionFact` in `apps/ia/admin.py` with Director/superuser edit and approval permissions, source URL/date review fields and no public CRUD endpoint; route admin writes through `ia.services`.
- [X] T023 [US1] Implement `public_knowledge()` in `apps/ia/selectors.py`: read only active `catalog.Program` fields (`code`, `name`, `degree`, `area`, `description`) and current `AdmissionCycle` (`code`, `registration_opens`, `registration_closes`), include only active approved `AdmissionFact` rows, and bound the combined prompt. `catalog.selectors.get_current_cycle()` raises `AdmissionCycle.DoesNotExist` when no cycle is current: catch it and treat dates as unavailable. Label dates from configured demo cycle codes as demo. Present any other dates as official only if an approved `schedule` fact's structured `cycle_code`, `registration_opens` and `registration_closes` exactly match the current catalog cycle; exclude unmatched schedule facts entirely and answer that verified dates are unavailable. A catalog date edit must invalidate the match on the next request.
- [X] T024 [US1] Implement `GeminiProvider` in `apps/ia/providers.py` using native `generateContent` and `GEMINI_API_KEY` in the request header, never a URL; map frontend roles to Gemini roles in order, set a system instruction using only the public snapshot, request one bounded text candidate with no tools/search, enforce the 8-second deadline and extract text plus `usageMetadata` without logging payloads.
- [X] T025 [US1] Implement `answer_from_model()` and an output guard in `apps/ia/services.py`: keep answers in Spanish and at most about 120 words, require admission relevance and form invitation, reject unsupported exact figures/dates/names, and make unknown/off-topic/application-status replies safe; keep live Gemini disabled until US3 and release gates complete. **Note:** US1's FAQ is the safe general answer in `apps/ia/faq.py`; US2's T035 adds the per-topic answers.
- [X] T026 [US1] Implement `ChatRequestSerializer` in `apps/ia/api/serializers.py` for `{messages}` with 1–20 oldest-first items, roles only `user|assistant`, trimmed non-empty `content` ≤500 characters for `user` items and ≤1,500 for `assistant` items (answers are ~120 words and come back as history), and a final `user` message; expose only `respuesta` and `fuente` in the response serializer.
- [X] T027 [US1] Implement anonymous `ChatView` in `apps/ia/api/views.py` with explicit `AllowAny` and `authentication_classes = []` (001's default JWT authentication would return 401 for a stale staff token left in the browser), `POST /api/v1/ia/chat/`, exact Spanish response fields and the 001 error envelope; annotate it for drf-spectacular so the generated schema matches `contracts/openapi.yaml` and does not require a Bearer token.
- [X] T028 [US1] Seed initially unapproved `AdmissionFact` rows in `apps/ia/management/commands/seed_admission_facts.py` from current official UNMSM program, admission guide and requirements pages. Include one concise sourced fact for each available topic: requirements, modality, schedules, cost policy and admission steps; record source URL/title/check date for each. Add a cycle-specific `schedule` fact with structured `cycle_code`, `registration_opens` and `registration_closes` only when the official calendar publishes the exact catalog cycle and dates. Leave a topic without an official published answer unseeded so the assistant admits the gap; never seed unverified exact fees or claim old cycle dates are current.
- [X] T029 [US1] Run the US1 tests on PostgreSQL and exercise the fake-provider public request in `specs/006-admission-assistant/quickstart.md`; verify catalog/fact edits affect the next answer and no actual Gemini request occurs.

**Checkpoint**: US1 works with a fake provider and approved public facts. Real visitor text is still never sent to Gemini.

## Phase 4: User Story 2 — FAQ fallback and monthly cost cap (Priority: P1)

**Goal**: The visitor receives an approved FAQ answer if Gemini is absent, slow, failing, unusable or over the spending cap.

**Independent Test**: Simulate missing key, timeout, provider error, invalid output and exhausted cap. Every valid question returns `200` with `fuente: faq`; no request exceeds the cap, including concurrent requests; the Director sees aggregate cap status.

### Tests for User Story 2 — write and observe failure first

- [X] T030 [P] [US2] Write `apps/ia/tests/test_faq.py` cases for greeting, programs, requirements, dates, modality/schedules, costs policy, steps, unknown facts and no current cycle, all grounded in the same catalog/fact snapshot and ending with a form invitation; run red before T035.
- [X] T031 [P] [US2] Write `apps/ia/tests/test_usage.py` PostgreSQL tests for a unique `(month, provider)` usage row shared by all Gemini models, model changes mid-month, UTC-month rollover, non-negative counters, conservative reservation/settlement, unknown-usage retention and concurrent requests never exceeding the configured US$5 cap; run red before T033–T034.
- [X] T032 [P] [US2] Write `apps/ia/tests/test_fallback.py` fake-provider tests for missing key, disabled paid gate, 8-second timeout, provider error, unusable/non-Spanish/off-topic output and cap exhaustion; assert `fuente: faq`, no provider details in responses, and ≤1-second FAQ path; run red before T034–T036.

### Implementation for User Story 2

- [X] T033 [US2] Add `AssistantUsage` to `apps/ia/models.py` and migration `apps/ia/migrations/0002_assistantusage.py`: unique first-day UTC `month` plus `provider='gemini'` across all Gemini models; `reserved_usd` and `spent_usd` decimal(12,6) non-negative; non-negative `llm_count`, `faq_count`, `error_count`, `timeout_count`; nullable `cap_reached_at`; `updated_at`; no visitor or transcript fields.
- [X] T034 [US2] Implement `reserve_budget()` and `settle_budget()` in `apps/ia/services.py` with a short `select_for_update()` transaction on the shared UTC-month Gemini row and invariant `spent_usd + reserved_usd ≤ monthly_cap_usd` across model changes; reserve the bounded prompt and maximum output at configured paid-tier prices before the call, settle measured usage, retain a full reservation when usage is unknown, and mark cap exhaustion visible to the team.
- [X] T035 [US2] Implement deterministic `faq_answer()` in `apps/ia/faq.py` for all seven topics from spec FR-006, composing current program/date answers from `public_knowledge()` and approved facts; unknown exact amounts, faculty, scholarships and application status must admit missing knowledge and invite the visitor to the form.
- [X] T036 [US2] Complete `answer_chat()` orchestration in `apps/ia/services.py`: FAQ when unconfigured/disabled, provider timeout/error, unusable output or budget exhaustion; `llm` only for a validated Gemini answer; update aggregate counts/error categories without message or answer storage.
- [X] T037 [US2] Add read-only `AssistantUsage` status to `apps/ia/admin.py` for Director/superuser, showing month, provider, aggregate counts across all Gemini models, spent/reserved USD and `cap_reached_at`, with no visitor-level detail.
- [X] T038 [US2] Run US2 tests and the FAQ/failure/cap scenarios in `specs/006-admission-assistant/quickstart.md`; verify `fuente` values, response bounds and no spend over cap under concurrent calls.

**Checkpoint**: The public endpoint works in FAQ mode without a Gemini key and switches cleanly on provider failures. Budget is enforced before calls.

## Phase 5: User Story 3 — Visitor privacy and abuse protection (Priority: P1)

**Goal**: Protect anonymous visitors' messages and the public endpoint while preserving the widget's existing request shape.

**Independent Test**: A fake Gemini transport receives no email, PE phone or DNI; invalid and throttled requests receive Spanish 400/429 errors, with `Retry-After`; logs and database contain no transcript or raw IP; attack prompts stay on admissions; the widget displays the privacy notice before input.

### Tests for User Story 3 — write and observe failure first

- [X] T039 [P] [US3] Write `apps/ia/tests/test_redaction.py` tests for email, Peruvian mobile/phone and 8-digit DNI replacement in every `user` and `assistant` message, preserving harmless text and checking the fake Gemini transport sees placeholders only; run red before T043.
- [X] T040 [P] [US3] Write `apps/ia/tests/test_throttles.py` PostgreSQL-cache tests for trusted-proxy client identification, rotating HMAC keys with no raw IP, 10 requests/minute, 60/hour, expiry, `Retry-After`, cache failure returning 503 and no Gemini call; run red before T044.
- [X] T041 [P] [US3] Extend `apps/ia/tests/test_chat_api.py` and `tests/contract/test_assistant_chat.py` with empty conversation, final non-user role, unsupported/system role, >20 items, >500-character visitor content, >1,500-character assistant content, a body over 48 KiB, a full legal conversation of ~42 KB that MUST return 200 (not 001's "La solicitud es demasiado grande."), a request carrying an expired or malformed Bearer token that MUST return 200, anonymous access, Spanish 400/429/503 envelopes and no provider call on rejected input; run red before T045.
- [X] T042 [P] [US3] Write `apps/ia/tests/test_privacy.py` and `apps/ia/tests/test_prompt_attacks.py` for no visitor text/answer/identifier in logs or durable tables, no `leads`/staff-data query in the chat path, no system-instruction disclosure, and refusal of off-topic/application-status requests; run red before T046–T048.

### Implementation for User Story 3

- [X] T043 [US3] Implement `redact_messages()` in `apps/ia/redaction.py` for email, Peruvian phone and 8-digit DNI-like patterns in the entire conversation before any provider call; replace with neutral placeholders and never log original or redacted prompt text.
- [X] T044 [US3] Implement `AssistantThrottle` in `apps/ia/throttles.py` using the trusted proxy IP solely to derive a rotating HMAC cache key, expiring minute/hour counters and 10/min plus 60/hour limits; keep only hashed keys, return Spanish `429 throttled` with `Retry-After`, and fail closed with Spanish 503 when the shared database cache is unavailable.
- [X] T045 [US3] With the route's 48 KiB body limit from T014a in place, enforce body and conversation limits in `apps/ia/api/serializers.py` and `apps/ia/api/views.py` before budget reservation or Gemini work; use `400 validation_error` for empty/invalid/too-long input, forbid system/tool roles, and keep the widget's `{messages}` request and `{respuesta, fuente}` response unchanged.
- [X] T046 [US3] Add strict server-side prompt and output checks in `apps/ia/services.py` and `apps/ia/providers.py`: no tools, no prospect/lead/staff lookup, no role override from visitor text, no instruction disclosure, no off-topic answer, and FAQ replacement for unsafe or non-Spanish Gemini output.
- [X] T047 [US3] Audit `apps/ia/api/views.py`, `apps/ia/services.py`, `apps/ia/providers.py` and `config/settings/base.py` logging so only request count, timing, source and error category persist; never log bodies, answers, raw IP, HMAC key or `GEMINI_API_KEY`.
- [X] T048 [US3] Add a required frontend handoff record in `specs/006-admission-assistant/frontend-alignment.md` for the exact pre-input notice “Respuestas automáticas generadas con un servicio de IA externo. No compartas datos personales (DNI, teléfono, correo).”; verify it in the separate frontend's `src/components/Asistente.tsx` during integration. **Note:** record written; verification in the widget happens in T055.
- [X] T049 [US3] Run US3 tests plus the 10 attack cases in `specs/006-admission-assistant/quickstart.md`; inspect fake-provider payloads, logs, cache keys, database tables and the frontend notice before enabling any real Gemini call.

**Checkpoint**: Validated public endpoint with privacy and abuse limits; provider remains disabled until the release gates below are complete.

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Verify the complete feature and close release governance.

- [X] T050 [P] Add a 20-question grounded-quality fixture and 10 prompt-injection fixture in `apps/ia/tests/fixtures/admission_questions.json` and `apps/ia/tests/fixtures/attack_prompts.json`, using official UPG source URLs and no real visitor text; evaluate ≥90% topical correctness and 100% form invitation against the approved public snapshot.
- [X] T051 [P] Update `.env.example` and `specs/006-admission-assistant/quickstart.md` with Gemini paid-project configuration, key secrecy, provider-disabled FAQ mode, monthly cap, official-source fact review and no live key in CI.
- [ ] T052 Recheck the actual Gemini project's active-billing status, processing region, retention terms, transfer basis, model availability and paid token prices; record evidence and reviewer decision in `docs/adr/0012-public-admission-assistant.md` before changing `ASSISTANT_GEMINI_ENABLED` to true anywhere visitors can send text.
- [X] T053 Obtain the constitution's two team approvals for `.specify/memory/constitution.md` v1.2.0 and team acceptance of `docs/adr/0012-public-admission-assistant.md`. **Do not merge 006 into `main` until both are done**: constitution v1.1.0 still limits public endpoints to registration, so the chat endpoint breaks it even in FAQ-only mode, and `main` is what gets deployed. Building and testing on the branch is allowed. Keep Gemini disabled until these and T052 are complete. **Done (2026-12-06):** Angela (project lead) approved constitution v1.2.0 and accepted ADR-0012, waiving the two-approval rule for this amendment; the exception is recorded in both documents. Merging 006 is unblocked; Gemini stays disabled until T052.
- [ ] T054 Confirm with the Director that approved `AdmissionFact` rows match current official UNMSM publications; verify official cycle dates have a matching approved `schedule` fact, configured demo cycle dates are labeled demo, and unmatched dates are withheld by `apps/ia/selectors.py`; document this in `specs/006-admission-assistant/frontend-alignment.md`.
- [ ] T055 Confirm the frontend team has the contract and notice from `specs/006-admission-assistant/frontend-alignment.md` §3/§5, then exercise the existing widget against `/api/v1/ia/chat/` as described in `specs/006-admission-assistant/quickstart.md`; record any agreed frontend change there.
- [X] T056 Run `ruff check`, `ruff format --check`, PostgreSQL `pytest --cov` (including ≥80% `apps/ia` coverage), migration dry-run and `spectacular --validate --fail-on-warn`; verify generated schema includes `specs/006-admission-assistant/contracts/openapi.yaml` and record results in `specs/006-admission-assistant/quickstart.md`.
- [X] T056a Retire the standalone preview: once T056 passes, delete `prototype/admission_assistant/` (or, if the team wants it for presentations, mark it superseded in `specs/006-admission-assistant/quickstart.md`); the Django endpoint is the only implementation. **Done:** marked superseded and kept for presentations; deleting it is a team decision.
- [ ] T057 Run end-to-end FAQ, Gemini success, outage, timeout, cache failure, throttle, concurrent budget and privacy scenarios from `specs/006-admission-assistant/quickstart.md`; after warm-up, measure at least 100 sequential responses per path on the target environment and confirm 95% of successful LLM answers ≤6 seconds and FAQ answers ≤1 second; verify no visitor text in logs and aggregate monthly Gemini spend ≤cap even after a model change. **Partial (2026-12-06):** automated scenarios pass with the fake provider, and local FAQ timing passes. Target-environment and live-Gemini runs remain blocked on T052/T053 and feature 005.

**Checkpoint**: Feature complete when all tests and governance gates pass. If the paid-project/privacy gate is pending, the public API may only run in FAQ mode with no Gemini calls.

## Dependencies & Execution Order

### Phase dependencies

```text
Phase 0 preview (T001–T007) ──────────────┐
Feature 001 foundation/catalog ───────────┴──► Setup (T008–T011) ──► Foundational (T012–T015, T014a)
                                                                       └──► US1 (T016–T029)
                                                                              ├──► US2 (T030–T038)
                                                                              └──► US3 (T039–T049)
US1 + US2 + US3 ──► Polish (T050–T057) ──► provider activation/release gates
```

US2 and US3 share US1's endpoint and public snapshot, but their tests and implementation can proceed in parallel after US1's checkpoint. Keep the real Gemini adapter disabled throughout. US2's budget and US3's privacy controls are both required before activation.

### Within each story

- Write the listed tests and verify failure before implementation. Build models before services, services before the public endpoint, and run the story checkpoint before moving on.
- `AdmissionFact` belongs to US1; `AssistantUsage` belongs to US2; the ephemeral throttle key belongs to US3. Their constraints are stated in their model/implementation tasks.
- No user story may bypass the provider-disabled setting, even in a local demo with real visitor messages.

### Parallel opportunities

- T010 and T011 touch different setup files; T013 and T014 create separate foundational files.
- US1 test files T016–T019 can be written in parallel; T020–T028 then follow their stated dependencies.
- US2 tests T030–T032 can be written in parallel. US3 tests T039–T042 can be written in parallel.
- After US1, US2's FAQ/budget files and US3's redaction/throttle files can be developed by different people; coordinate changes to `apps/ia/services.py` and `apps/ia/api/views.py` sequentially.
- T050 and T051 can proceed in parallel after the user-story checkpoints.

### Parallel example: User Story 1

```text
Developer A: T016 in apps/ia/tests/test_facts.py and T017 in apps/ia/tests/test_public_knowledge.py
Developer B: T018 in apps/ia/tests/test_provider.py and T019 in apps/ia/tests/test_chat_api.py
After red tests: T020 model → T021 service → T022 admin / T023 selector → T024 provider → T025–T028 API and seed
```

### Parallel example: User Story 2

```text
Developer A: T030 in apps/ia/tests/test_faq.py → T035 in apps/ia/faq.py
Developer B: T031 in apps/ia/tests/test_usage.py → T033 model → T034 budget service
After both: T032 fallback test → T036 orchestration → T037 admin → T038 validation
```

### Parallel example: User Story 3

```text
Developer A: T039 in apps/ia/tests/test_redaction.py → T043 in apps/ia/redaction.py
Developer B: T040 in apps/ia/tests/test_throttles.py → T044 in apps/ia/throttles.py
After both: T041–T042 contract/privacy tests → T045–T048 integration → T049 validation
```

## Implementation Strategy

### First functional increment

Complete Phase 0 for a standalone FAQ preview. After feature 001 lands, complete setup and foundation, then US1 with fake Gemini and approved facts. This validates the widget contract and grounded answers without a live provider.

### MVP delivery

Complete US2 and US3 before using a real Gemini key. FAQ mode is the safe demo path while account-specific privacy review and team approvals are pending. The specified LLM chatbot is complete only after the paid-project, privacy, constitution and ADR gates pass.

### Incremental verification

Run each story's focused PostgreSQL tests at its checkpoint, then the full quality gates once in Polish. Keep the 20-question and 10-attack sets free of real visitor content and verify the actual frontend notice before release.
