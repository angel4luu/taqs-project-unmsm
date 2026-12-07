# Research: Admission Assistant

**Date**: 2026-11-30. Decisions R1–R9 resolve the plan's technical unknowns. Provider and legal
facts are time-sensitive and must be rechecked for the actual account before activation.

## R1. Frontend contract and app boundary

- **Decision**: Implement only `POST /api/v1/ia/chat/` with `{messages}` →
  `{respuesta, fuente}`. The `ia` app reads `catalog` and its own public facts, never `leads`.
- **Rationale**: The widget's existing client and constitution I fix the external shape.
- **Alternatives considered**: a new `/assistant/` route or English response keys would require
  an unnecessary frontend change; reusing feature 002's prediction services would couple the
  anonymous path to private lead data.

## R2. Grounded public knowledge

- **Decision**: Read active programs and current-cycle dates from 001's catalog on each request.
  Read only Director-approved `AdmissionFact` rows for requirements, modality, schedules, costs
  policy and admission steps. Each fact records source URL, source title and review date. Seed
  initial facts from [UNMSM's official program catalog](https://posgrado.unmsm.edu.pe/programas/areas/ingenieria),
  [admission guide](https://posgrado.unmsm.edu.pe/admision/guia),
  [requirements](https://posgrado.unmsm.edu.pe/admision/requisitos), and the relevant
  [cycle calendar](https://posgrado.unmsm.edu.pe/admision/cronograma/2026-II). These are source
  references, not a claim that the 2026-II dates remain current. The 001 cycle has no provenance
  field, so configured demo cycle codes are explicitly labeled demo. All other cycle dates are
  shown as official only when an approved schedule fact's structured code and dates match the
  current catalog cycle; unmatched schedule facts are excluded. A Director enters and approves
  official dates before public release.
- **Rationale**: Official UPG pages are authoritative; reviewed snapshots keep answers fast and
  prevent live page changes from silently altering content. The official guide currently lists
  more than three steps, so spec FR-002 now says "published admission steps".
- **Alternatives considered**: live scraping or web search per message adds latency and unsafe
  content; hard-coded FAQ dates become stale; treating a demo cycle as an official open cycle
  would mislead visitors.

## R3. Language model and provider adapter

- **Decision**: Use Gemini Developer API `generateContent`, model `gemini-3.5-flash-lite`,
  configurable by environment with `GEMINI_API_KEY`, no tools/web search, bounded prompt,
  output limit and an 8-second deadline. Require an active-billing Cloud project for public use.
  Isolate it behind `ia.providers` with a fake for tests. Keep the model off until ADR-0012's
  account-specific privacy/transfer gate is cleared.
- **Rationale**: [Official model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
  identifies a small model; [pricing](https://ai.google.dev/gemini-api/docs/pricing) gives
  paid rates, and [terms](https://ai.google.dev/gemini-api/terms) say only paid-project API
  prompts and answers are excluded from product improvement.
- **Alternatives considered**: FAQ only misses the feature's LLM requirement; live browsing
  raises latency and prompt-injection risk; a larger model raises cost without a demonstrated
  quality need. Reassess model choice if the 20-question quality set misses the 90% target.

## R4. Privacy and cross-border handling

- **Decision**: Show the widget notice before typing. Redact email, PE mobile/phone and 8-digit
  DNI patterns in every visitor-supplied message before provider transfer. Do not send names,
  lead data or server-side identifiers; never log/store messages or answers. Keep provider
  disabled until the actual account's location, retention settings, notice and transfer basis
  are reviewed under Ley 29733 and DS 016-2024-JUS.
- **Rationale**: [The official regulation](https://www.gob.pe/institucion/anpd/normas-legales/6554453-16-2024-jus)
  addresses personal-data transfers. Pattern redaction is useful but cannot guarantee that
  arbitrary free text has no identifying information. Google's paid-service terms permit
  limited abuse logging and processing in countries where Google operates. Unpaid Gemini API
  use permits product improvement and human review, so a free-tier key is only for synthetic
  prompts and cannot serve public visitor chat.
- **Alternatives considered**: treating redaction as full anonymization is unjustified;
  omitting the notice hides an external transfer; retaining transcripts violates the spec.

## R5. Anonymous abuse control

- **Decision**: Use one trusted-proxy-derived client IP only to form a rotating HMAC cache key.
  Store expiring minute/hour counters, never raw IP; 10 requests/minute and 60/hour. Enforce a
  bounded request body and per-message limits before any provider work. If the shared cache
  fails, return a safe 503 and make no provider call.
- **Rationale**: 001 already uses PostgreSQL-backed cache. The widget has no Turnstile token.
  An expiring keyed counter is the minimum state needed for per-visitor limits; it remains an
  abuse-control pseudonym for privacy review, not an analytics identifier.
- **Alternatives considered**: DRF's raw-IP cache key retains direct IP; process-local counters
  diverge across workers; adding a widget bot check changes the frontend contract.

## R6. Monthly hard cap

- **Decision**: Keep one `AssistantUsage` row per UTC month for Gemini across all model changes.
  Under a database row lock, reserve
  the conservative maximum call cost before calling the provider; settle to reported cost only
  on a successful measured response. Keep full reservation when usage is unknown. Stop calls
  before a reservation could exceed the configurable cap, then return `faq`.
- **Rationale**: A post-call counter cannot prevent concurrent calls from exceeding a hard cap.
  Bounded prompt bytes and output tokens permit a conservative reserve at the configured price.
- **Alternatives considered**: provider dashboard budget is delayed and not a per-request gate;
  cache-only accounting can be lost; a global lock held across the network call harms latency.

## R7. FAQ and output guard

- **Decision**: Deterministic topic rules cover greeting, programs, requirements, dates,
  modality/schedules, costs and process steps. They compose answers from the same approved
  public snapshot. Unknown/off-topic/application-status questions receive a safe fixed answer.
  The server rejects unusable LLM output and returns the FAQ answer with `fuente: faq`.
- **Rationale**: This makes provider failure invisible to visitors while preventing unsupported
  exact figures or off-topic output. Every response ends with the form invitation.
- **Alternatives considered**: static browser FAQ hard-codes dates and program names; returning
  raw provider output risks invented facts; a second LLM guard increases cost and latency.

## R8. Verification and provider failure

- **Decision**: Test serializer errors, HMAC throttle expiry, redaction, cache failure, budget
  concurrency, provider failure/timeout, output guard, unknown facts, empty cycle, and log
  privacy on PostgreSQL. Use a fake provider for all automated tests; no live model calls in CI.
  Run the 20-question and 10-attack evaluation before activation.
- **Rationale**: The constitution requires contract and domain tests; live tests are costly and
  nondeterministic.
- **Alternatives considered**: mock only the view would miss service and budget races;
  calling a live provider in CI would make results unstable.

## R9. Current project dependency

- **Decision**: Plan against feature 001's catalog, error envelope, cache and Django skeleton.
  Feature 006 may be designed now but runtime validation starts after 001's foundation exists.
- **Rationale**: The repository currently has the 001 design, not application code. The
  assistant uses the same services and conventions once implemented.
- **Alternatives considered**: duplicate catalog or core code in 006 would violate the modular
  monolith and increase integration work.
