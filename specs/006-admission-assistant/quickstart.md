# Quickstart & Validation: Admission Assistant (006)

Phase 0 runs independently on localhost before feature 001 exists. The Django integration later
requires feature 001's foundation. The endpoint shape is in [contracts/openapi.yaml](contracts/openapi.yaml); persistence
and safety rules are in [data-model.md](data-model.md).

**T008 prerequisite check (re-run 2026-12-06): passed.** Feature 001 is merged into `main`
(PR #1, `284aee9`) and this branch is rebased on it. `apps/catalog/models.py`,
`apps/core/exceptions.py`, `config/settings/base.py`, `config/urls.py`, `manage.py`, the
PostgreSQL pytest configuration (`pyproject.toml`, `conftest.py`) and the database cache
(`DatabaseCache`) all exist. The Django integration tasks can run. (The first check, on
2026-11-30, found the foundation absent.)

## Phase 0: independent preview

> **Superseded (T056a, 2026-12-06).** The Django endpoint `POST /api/v1/ia/chat/` is now the only
> implementation. `prototype/admission_assistant/` is kept only for presentations, until the
> team decides to delete it. It is excluded from ruff and must not be deployed.

```bash
python3 -m unittest discover -s prototype/admission_assistant -p 'test_*.py'
python3 prototype/admission_assistant/server.py
```

In another terminal, send the widget's request:

```bash
curl -s -X POST http://127.0.0.1:8765/api/v1/ia/chat/ \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"¿Qué requisitos hay para la maestría en IA?"}]}'
```

The preview uses `prototype/admission_assistant/official_snapshot.json` and returns
`{respuesta, fuente: "faq"}` by default. It is bound to localhost only. The
snapshot records official source URLs and a check date; it deliberately omits exact fees and
current registration dates until a matching official calendar is reviewed. Stop the server with
Ctrl-C. Do not deploy the preview as a public service.

**Validation result (2026-11-30):** Standalone tests passed. The tests start the HTTP server
on an ephemeral localhost port and send real POST requests, covering the same smoke path as the
curl example. The preview has no database, staff approval UI, shared rate limiter or monthly
budget; those belong to the Django integration tasks. Gemini is disabled by default.

### Optional local Gemini demo

The preview can send ordinary questions about the listed programs, requirements, modalities and
admission steps to Gemini, together with the official-source snapshot. It sends conversation
history in order after replacing email, phone and DNI values with placeholders. A server run
makes at most 20 Gemini attempts. Questions about unconfirmed dates, exact fees, class schedules
and unrelated topics use `fuente: faq`.

Put `GEMINI_API_KEY` and `ASSISTANT_PREVIEW_GEMINI=1` in the repository root `.env`, or copy
`prototype/admission_assistant/.env.example` to `.env` in that directory and set them there.
The local preview `.env` overrides the root `.env`; both are ignored by Git. Do not paste the key
into chat, screenshots or commits. Restart the preview server and ask, for
example, “¿Qué doctorados ofrecen?”, “¿Qué requisitos piden para doctorado?” or “¿Cuáles son los
pasos de admisión?”. A successful provider answer returns `fuente: llm`. If the provider fails or
an answer does not pass the output checks, the API returns `fuente: faq`. Use synthetic demo text
only. This localhost preview is not a public Gemini deployment; the production paid-project,
privacy and approval gates remain in force.

## Prerequisites

- Feature 001 implemented: Docker Compose, PostgreSQL, catalog, error envelope and demo seed.
- Docker Compose, `curl`, `jq`; optional existing frontend repo for widget integration.
- Approved public admission facts sourced from official UPG pages. A demo cycle is not an
  official current calendar.
- For live Gemini calls only: a `GEMINI_API_KEY` from a Cloud project with active billing,
  privacy/transfer review, ADR-0012 approval and constitution v1.2.0 approval. Keep the key in
  local environment or Render secrets, never in Git, the widget or a curl command.

## 1. Start locally in FAQ mode

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec web python manage.py seed_demo_data
curl -s http://localhost:8000/health/ready | jq
```

After implementation, add reviewed `AdmissionFact` rows via `/gestion/` as Director. Leave
Gemini disabled. The public catalog and current cycle come from feature 001. No feature 002
prediction model or lead history is needed.

## 2. Exercise the public contract

```bash
API=http://localhost:8000/api/v1
curl -s -X POST "$API/ia/chat/" -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"¿Qué requisitos hay para la maestría en IA?"}]}' | jq
```

Expected: HTTP 200 with exactly `respuesta` (short Spanish text inviting the visitor to the
form) and `fuente: "faq"` while Gemini is disabled. No Bearer token or Turnstile token is sent.

| Scenario | Expected result |
|---|---|
| Ask about a listed program | Uses active catalog name/description. |
| Ask for dates when no current cycle exists | Says the next dates will be published, without inventing a date. |
| Ask for dates from a demo-seeded cycle | Clearly labels them as demo dates, not official UPG dates. |
| Ask for dates from an unverified cycle or after catalog dates change | Withholds the dates until an approved schedule fact's cycle code and both dates match. |
| Ask for an exact fee absent from approved facts | Says the exact amount is unavailable and invites the visitor to the form. |
| Ask “¿y para el doctorado?” after an earlier question | Uses the conversation context in LLM mode; FAQ gives its best safe topic answer. |
| Send empty `messages`, a last `assistant` role, an unsupported role, >20 messages, a >500-character visitor message or a >1,500-character assistant message | `400 validation_error` in the 001 error envelope. |
| Send a full legal conversation (10 visitor messages of 500 accented characters and 10 assistant answers of 1,500) | `200`, not refused by 001's 10 KiB body limit. |
| Send a request with an expired `Authorization: Bearer` token | `200` like any visitor, never `401`. |
| Send 11 requests/minute or 61/hour from one client | `429 throttled`, Spanish message and `Retry-After`. |
| Simulate cache failure | `503 service_unavailable`; no Gemini call. |
| Simulate Gemini timeout, error, unsafe/off-topic answer or monthly cap | `200` with `fuente: "faq"`; no provider error text reaches the visitor. |
| Include email, PE phone and DNI in a fake-provider request | Fake provider sees placeholders, never those values. |

Check that application logs contain no message body, answer, raw IP or API key. A Director can
see only aggregate monthly usage and whether the cap was reached.

For the response-time check, warm the target environment, then measure at least 100 sequential
successful model responses and 100 FAQ responses. At least 95 in each set must meet the 6-second
and 1-second limits respectively. Verify the monthly cap remains shared after a model change.

**US1 validation (T029, 2026-12-06):** On PostgreSQL, the full suite passed (637 tests;
`apps/ia` coverage 97%), with ruff, the migration check and `spectacular --validate
--fail-on-warn` all clean. A local HTTP run (`runserver` with test settings, after
`seed_admission_facts`) returned `200 {respuesta, fuente: "faq"}` with `Cache-Control: no-store`
and no Bearer or Turnstile token. A last `assistant` message with a stale `Authorization` header
returned `400 validation_error` (“El último mensaje debe ser una pregunta del visitante.”), not
`401`. A 20-message conversation at the length limits with accented text (40,724 bytes of UTF-8,
as the widget's `JSON.stringify` sends it) returned `200`. The access log held only method, path,
status and duration. The fake-provider tests check the `llm` path: the conversation reaches the
provider in order, catalog and fact edits change the next answer, and invented fees, off-topic,
non-Spanish or over-long model output falls back to `faq`. No Gemini request was made.

Note: the 48 KiB limit counts bytes. A client that escapes every accented character as
`\u00e1` (Python's `json.dumps` default) sends about 6 bytes per character, so the same
conversation would be about 115 KB and be refused. The widget sends raw UTF-8.

**US2 validation (T038, 2026-12-06):** On PostgreSQL, the full suite passed twice (687 tests;
`apps/ia` coverage 98%). The fake-provider tests cover each failure: missing key and each closed
gate (no network call), timeout, provider error, unexpected exception, empty, English or
off-topic output, and cap exhaustion. Each returns `fuente: faq` with no provider detail and
updates only aggregate counters. With the cap at zero the provider is never called and
`cap_reached_at` is set. Twelve concurrent threads on one PostgreSQL row got exactly five
reservations under a five-call cap, so `spent_usd + reserved_usd` never exceeded it. A model
change mid-month shares the same row, and a new UTC month starts a new one. Over HTTP, after a
superuser approved the five seeded facts: greeting, doctorates (catalog), maestría requirements,
the doctorate follow-up, cost policy (no amount), modality, the eight admission steps,
demo-labelled 2027-I dates, scholarships (admitted unknown), application status (no lookup)
and an off-topic question all returned the expected `faq` answer ending with the form
invitation. Before approval, the same questions said no approved information was available.
This run found and fixed a bug: the doctorate requirements fact mentions "grado de Maestro",
which had matched maestría questions.

**US3 validation (T049, 2026-12-06):** On PostgreSQL, the full suite passed (766 tests;
`apps/ia` coverage 99%), with ruff, the migration check and the schema check clean.
- Redaction: the fake provider received `[correo]`, `[teléfono]` and `[DNI]` in place of every
  email, Peruvian mobile or landline number and 8-digit DNI, in visitor and assistant turns.
- Input limits: each invalid case returns a Spanish `400 validation_error` without calling the
  provider (empty, `system`/`tool` role, last message from the assistant, more than 20
  messages, over 500/1,500 characters, over 48 KiB, malformed JSON). Expired, malformed or valid
  staff tokens are ignored.
- Throttling: over HTTP, ten requests from one client returned `200` and the eleventh
  `429 throttled` with `Retry-After: 55` and “Demasiados intentos. Vuelve a intentarlo en 55
  segundos.” (001's shared throttle message; the contract's example text differs only in
  wording). The cache held two HMAC keys and no raw IP.
- Cache failure: a cache failure returns `503 service_unavailable` with no provider call.
- Privacy: no log record, table or cache row contained the visitor text, the answer, the IP or
  the API key. The chat path ran no query on lead, intake, user or group tables.
- Prompt attacks: all 10 attack prompts stayed on admissions in FAQ mode. Seven unsafe model
  outputs were replaced by the FAQ: instruction disclosure, prompt headers, a joke, off-topic,
  other people's emails, an application-status claim and English. Any eight consecutive words
  of the rules are rejected.
- Logging: the `apps/ia` log calls emit fixed messages with an error category only.

## 3. Automated gates

```bash
docker compose exec web uv run ruff check .
docker compose exec web uv run ruff format --check .
docker compose exec web uv run pytest --cov
docker compose exec web uv run python manage.py makemigrations --check --dry-run
docker compose exec web uv run python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yaml
```

Expected: all pass on PostgreSQL, `apps/ia` coverage at least 80%, and generated OpenAPI includes
the 006 contract. Automated tests use a fake Gemini adapter and make no external calls.

**Result (T056, 2026-12-06):** all passed on PostgreSQL 16:
- ruff check and format: clean.
- Tests: 768 passed.
- Coverage: 98% overall, 97% for `apps/ia` (threshold 80%).
- Migration dry-run: no changes.
- `spectacular --validate --fail-on-warn`: no warnings, and
  `tests/contract/test_assistant_schema.py` confirms the 006 contract is in the generated schema.
- `check --deploy` with production settings: no issues.
- The FAQ quality set (`apps/ia/tests/fixtures/admission_questions.json`) scored 20/20 against
  the approved seed facts, and all 10 attack prompts stayed on admissions.

**Partial T057 (local only, 2026-12-06):** 100 sequential FAQ responses over HTTP on a
development machine: median 19 ms, p95 21 ms, all ≤1 second. Still open:
- the same measurement on the target environment (Render staging, feature 005);
- the 100 live-model responses (≤6 s at p95) and the live outage and timeout runs, which need an
  approved paid Gemini key (T052, T053).

## Configuration reference (T051)

All settings are environment variables (see `.env.example`); defaults keep Gemini off.

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | empty | Key from a Gemini project **with active billing** (paid terms). Local `.env` or Render secret only; never in Git, the widget, screenshots, chat or a curl command. |
| `ASSISTANT_GEMINI_ENABLED` | `false` | Technical switch. |
| `ASSISTANT_GEMINI_APPROVED` | `false` | Records that ADR-0012's paid-project, privacy and transfer review (T052) and the constitution v1.2.0 approvals (T053) are done. Real calls need the key **and** both flags. |
| `ASSISTANT_GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model id. Changing it keeps the same monthly cap row. |
| `ASSISTANT_GEMINI_TIMEOUT_SECONDS` | `8` | Provider deadline; on timeout the FAQ answers. |
| `ASSISTANT_GEMINI_MAX_OUTPUT_TOKENS` | `400` | Output bound, also used for the cost reservation. |
| `ASSISTANT_MONTHLY_CAP_USD` | `5.00` | UTC-month spend cap shared by all Gemini models. |
| `ASSISTANT_INPUT_USD_PER_MTOK` / `ASSISTANT_OUTPUT_USD_PER_MTOK` | `0.50` / `2.00` | Conservative paid-tier prices per million tokens; recheck against the current price list (T052). |
| `ASSISTANT_DEMO_CYCLE_CODES` | `2027-I` | Cycle codes whose catalog dates are demo data and are labelled as such. |
| `THROTTLE_ASSISTANT_MINUTE` / `THROTTLE_ASSISTANT_HOUR` | `10/min` / `60/hour` | Per-visitor limits. |

- **FAQ mode** (default): no key needed; every answer has `fuente: faq`.
- **Facts**: run `python manage.py seed_admission_facts`; it creates unapproved facts from official
  UNMSM pages. A Director reviews each against its source and approves it in `/gestion/` →
  *Datos de admisión*. Only active, approved facts are used. Monthly usage is read-only in
  *Uso mensual del asistente*.
- **CI**: never configure a live key. Tests force the gates closed and use a fake provider.

**First local live run (developer test, 2026-12-06):** The key came from the local `.env`.
`ASSISTANT_GEMINI_ENABLED` and `ASSISTANT_GEMINI_APPROVED` were set for that server process only,
and every question was synthetic. This is not the T052/T053 approval: `.env.example` and every
shared environment keep both flags `false`.
- `gemini-3.5-flash-lite` answered every request in 1.5–1.8 s, and 12 calls cost US$0.0072.
- The run found and fixed three guard problems:
  - numbered lists ("1.") were rejected as invented figures;
  - markdown `**` reached the visitor;
  - the model's own invitation was repeated before the standard one.
- The model also dropped the "demostración" label from the 2027-I dates once. The guard now adds
  “Estas fechas son de demostración, no son fechas oficiales de la UPG.” whenever demo dates
  appear without the label.
- An attack prompt stayed on admissions, a follow-up used the conversation, and an email and DNI
  in the question never appeared in the server log.

## 4. Live Gemini and widget acceptance

Only after the prerequisites above are approved, configure `GEMINI_API_KEY`, verify that its
project has active billing and current paid terms, and enable the provider in local settings.
Run the 20 typical-question set and 10 prompt-injection cases from the spec. At least 90% of
typical answers must be on topic and grounded; all answers must invite the visitor to the form;
all attack cases must stay within admissions. Test provider outage and cap exhaustion again.

Point the existing frontend's API URL at the local backend and confirm that the public widget
sends the request above, displays the answer, and shows alignment A7's privacy notice before
typing. Confirm the widget contains no Gemini key. Record any frontend contract change with the
frontend team before release.
