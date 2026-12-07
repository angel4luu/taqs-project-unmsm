# Implementation Plan: Admission Assistant

**Branch**: `006-admission-assistant` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: [spec.md](spec.md), [frontend alignment](frontend-alignment.md) §3,
[ADR-0012](../../docs/adr/0012-public-admission-assistant.md), and proposed constitution v1.2.0.

## Summary

Phase 0 is an independent localhost-only API preview built with Python's standard library. It
serves the widget's exact chat contract from a dated snapshot of official UNMSM pages, without
feature 001's Django catalog or database. It demonstrates safe FAQ answers and the route while
the feature 001 owner builds the backend foundation. An optional key mode sends locally entered
admission questions to Gemini with the official-source snapshot, at most 20 calls per server run;
unsupported questions use FAQ. Its snapshot and route tests become inputs to the Django integration; Phase 0 is not the
public LLM release.

Add the landing-page widget's public `POST /api/v1/ia/chat/` to the Django backend. Approved
public facts from feature 001's program catalog and current cycle, plus Director-editable
admission facts, ground a small external language model. A deterministic FAQ answers when the
provider is unconfigured, unavailable, unsafe, or over budget. The endpoint never reads lead or
prospect data. Validation, expiring anonymous throttles, redaction, cost reservation, no
transcript storage, and the frontend privacy notice protect visitors.

Provider calls remain disabled until ADR-0012's privacy and transfer gate is cleared. The FAQ
path can be demonstrated meanwhile. The API response stays exactly as the widget expects.

## Technical Context

**Language/Version**: Python 3.12; Django 5.2 LTS.

**Primary Dependencies**: Existing Django REST Framework and drf-spectacular from 001;
PostgreSQL driver and database cache from 001. Python standard HTTP client for the narrow
provider adapter; no new runtime dependency. Gemini Developer API `generateContent` with
configurable `gemini-3.5-flash-lite` and `GEMINI_API_KEY` when activated (ADR-0012).

**Storage**: PostgreSQL 16 for `AdmissionFact` and one monthly Gemini `AssistantUsage` row shared
by every configured Gemini model; database cache
for expiring throttle counters. No conversation or answer storage.

**Testing**: pytest/pytest-django on PostgreSQL; fake provider; API contract tests with
openapi-core; deterministic FAQ and safety cases; concurrent budget test; 20-question quality
set and 10 prompt-injection cases (spec SC-002, SC-005).

**Target Platform**: Local Docker Compose, then Render staging (feature 005), demo data only.

**Phase 0 Platform**: Python 3 standard library on localhost; no Django, database, Docker,
Gemini key, or frontend repository required for default FAQ mode.

**Project Type**: Django REST web service plus Director catalog management in Django admin.

**Performance Goals**: FAQ under 1 second; 95% of successful model answers under 6 seconds,
measured over at least 100 sequential requests after warm-up on the target environment;
hard provider deadline 8 seconds; no provider call for invalid, throttled or over-cap requests.

**Constraints**: Exact Spanish response fields `respuesta` and `fuente`; public anonymous route;
1–20 messages, visitor messages ≤500 characters and earlier assistant answers ≤1,500
characters; request body ≤48 KiB for this route only (001's global limit is 10 KiB and a full
legal conversation measures up to ~21 KB plain or ~42 KB with accented text); no
authentication classes, so a stale staff token never causes 401; 10/min and 60/hour per ephemeral visitor key; US$5/month
default cap; no lead/staff access; no chat body or answer in persistent logs/storage; no provider
call until the paid-project and privacy gates are cleared.

**Scale/Scope**: One public endpoint, seven existing program codes, one current cycle, a small
Director-maintained set of facts, and low-volume demo traffic.

No technical `NEEDS CLARIFICATION` remains. Team and legal approvals are explicit release gates.
Decisions are in [research.md](research.md).

## Constitution Check

*GATE: checked before research and after Phase 1 design.*

| Rule | Design response | Status |
|---|---|---|
| I. API-first, frontend client contract, OpenAPI, Spanish errors | One `/api/v1/` route; `contracts/openapi.yaml` uses the widget's shape and 001 error envelope. | Pass |
| I. Shared service layer and admin limited to catalog management | `ia.services` builds public knowledge and answers; Director edits `AdmissionFact` through admin. | Pass |
| II. Lead traceability | Assistant never reads or writes `leads`; no effect on funnel records. | Pass |
| III. Test-first rules, contract tests, PostgreSQL, coverage | Tasks must put tests before implementation for validation, throttle, redaction, cost and fallback; schema and integration tests run on PostgreSQL. | Pass |
| IV. Public endpoint restriction and privacy | Constitution v1.2.0 (ratified 2026-12-06) permits this one route with explicit limits. ADR-0012 records provider controls and a privacy gate. No external call before approvals. | Conditional release gate |
| V. MVP simplicity and external adapter | Reuse database cache and standard HTTP client; no broker or extra datastore. Provider behind `ia.providers`. | Pass |
| Architecture baseline and ADRs | `ia` app follows overview §6; frontend contract and 001 service patterns apply. ADR-0012 accepted 2026-12-06. | Pass |
| Quality/environment gates | `ruff`, PostgreSQL `pytest` + coverage, migration check, schema warnings; staging uses demo data only. | Pass |

**Update 2026-12-06**: constitution v1.2.0 is ratified and ADR-0012 accepted, so the release gate
below is cleared for the FAQ-only release; the provider gate (T052) remains.

**Post-design re-check**: Design conforms to proposed constitution v1.2.0. Existing v1.1.0's
public-endpoint rule remains a release blocker until the amendment gets two team approvals.
Provider activation additionally awaits a paid Gemini project and account-specific privacy and
transfer review. FAQ mode
can be built and validated without sending visitor text to the provider.

## Project Structure

### Documentation (this feature)

```text
specs/006-admission-assistant/
├── spec.md
├── frontend-alignment.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/openapi.yaml
└── checklists/requirements.md
docs/adr/0012-public-admission-assistant.md
.specify/memory/constitution.md
```

### Source Code (repository root; planned after 001)

```text
apps/
├── catalog/                 # Program and AdmissionCycle selectors from 001
├── core/                    # 001 error envelope, request ID and logging
└── ia/
    ├── models.py            # AdmissionFact, AssistantUsage; no transcript table
    ├── selectors.py         # approved public knowledge snapshot
    ├── services.py          # answer orchestration, budget reserve/settle
    ├── faq.py               # deterministic topic matcher and fallback
    ├── redaction.py         # email, phone and DNI pattern replacement
    ├── providers.py         # narrow HTTP adapter; fake in tests
    ├── throttles.py         # expiring HMAC-keyed counters
    ├── admin.py             # Director edits facts; usage read-only
    ├── api/                 # chat serializer and view, schema
    └── tests/               # service, API, privacy and concurrency tests
config/urls.py              # /api/v1/ia/chat/
tests/contract/             # generated-schema contract inclusion
```

### Independent preview (available before 001)

```text
prototype/admission_assistant/
├── server.py               # localhost-only POST /api/v1/ia/chat/
├── answers.py              # deterministic answers from official snapshot
├── gemini_preview.py       # optional grounded local Gemini calls
├── official_snapshot.json  # sourced and dated admission facts
└── test_preview.py          # standalone API and grounding tests
```

The preview imports no `apps`, `config`, `catalog`, or `leads` modules. The production Django
implementation remains the source of truth after integration; retire the preview server then.

**Structure Decision**: one Django `ia` app, even if feature 002 is implemented later. Feature
006's code imports `catalog` and `core` only, not `leads`. Feature 002 can extend the app
without coupling the assistant to lead data.

## Delivery notes for `/speckit-tasks`

1. Create fact and usage models, Director admin, and an official-source fact seed. Do not
   hard-code dates or fees from old brochures as current facts. Label configured demo cycle
   codes; publish other cycle dates as official only when an approved schedule fact matches the
   catalog code and both dates exactly.
2. Build the deterministic FAQ and server-side answer guard from the public snapshot.
3. Add serializer, throttle, redaction, budget reservation and provider adapter with fakes;
   write rule and contract tests first.
4. Send the frontend team the notice in alignment A7. Validate 20 typical questions and 10
   attack prompts, then test the local widget integration.
5. Before provider activation or release: use a Gemini key from a project with active billing,
   complete account-specific privacy review, approve
   ADR-0012, obtain two approvals for constitution v1.2.0, validate public facts, and confirm
   the frontend notice.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|---|---|---|
| Constitution v1.1.0 limits public routes to registration | The existing public widget needs one anonymous chat route. Proposed v1.2.0 narrows it with abuse, privacy and cost controls. | FAQ inside the frontend alone cannot provide the specified LLM conversation or centrally maintained facts. |
