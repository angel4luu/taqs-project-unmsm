# ADR-0012: Public admission assistant provider and data handling

- **Status:** Accepted (2026-12-06)
- **Date:** 2026-11-30
- **Deciders:** UPG/FISI project team; privacy and transfer review before provider activation
- **Acceptance:** accepted 2026-12-06 by Angela (project lead) on behalf of the team, together
  with constitution v1.2.0 (single approval, recorded as an exception). Acceptance covers the
  design and the FAQ-only release. It does not clear the provider gate: Gemini stays disabled
  for visitors until the paid-project, privacy and transfer review (feature 006 T052) is done.

## Context

Feature 006 adds one anonymous chat endpoint to the existing admissions site. The frontend
already sends `{messages}` and expects `{respuesta, fuente}`. Visitor text may contain personal
data despite the widget notice. The endpoint must answer from official public admission facts,
keep working without a provider, and respect a US$5 monthly cap in a demo-data MVP. The current
constitution excludes a public assistant, so its v1.2.0 amendment is part of this decision.

## Decision

We will use the Gemini Developer API `generateContent` endpoint with configurable model
`gemini-3.5-flash-lite`, standard paid processing, no tools or web search, a short output limit,
and an 8-second server deadline. The `GEMINI_API_KEY` stays in an environment variable. The
adapter sends only a bounded
conversation after redacting email, Peruvian phone and 8-digit DNI patterns, plus a bounded
snapshot of approved public facts. It sends no prospect, lead, staff, or server-side visitor
identifier. It never stores a provider conversation ID. The backend stores no chat transcripts,
answers or raw IPs and does not log provider request/response bodies.

The model must answer only from supplied facts in Spanish, admit when a fact is absent, and end
with an invitation to the registration form. The server checks the output's language, length,
topic and invitation. An unusable response, provider error, timeout, missing key or exhausted
budget yields the deterministic FAQ response with `fuente: faq`.

The default monthly cap is US$5, configurable by environment. Before a provider call, a short
database transaction reserves a conservative maximum cost in the current UTC month. The
reservation includes the complete bounded prompt and maximum output at the configured model's
worst applicable token prices. Concurrent requests lock the month row. A successful response
settles to its reported usage; a request with unknown usage keeps its full reservation. Calls
stop when another reservation would exceed the cap. A configured price increase or model change
requires updated cost settings before calls resume. Counts, latency, source and error category
are the only durable usage statistics.

For anonymous throttling, the backend keeps only expiring counters keyed by a rotating HMAC of
the trusted client IP in the shared database cache: 10 requests/minute and 60/hour. The HMAC
secret is separate from application secrets; counters expire after their window and are never
logged or used for analytics. If the cache is unavailable, the assistant fails closed with a
Spanish 503; it does not make a provider call. Each request is limited to 20 messages of at most
500 characters each; the last must be from `user`.

The **provider integration remains disabled** until the API key belongs to a Cloud project with
active billing, the team records the actual account's processing location, retention terms,
contractual transfer basis and visitor notice, and obtains a privacy/legal review under Ley
29733 and DS 016-2024-JUS. Google's unpaid Gemini terms allow use of prompts and answers to
improve products and warn against submitting personal information. A free-tier key is therefore
for synthetic test prompts only, never public visitor text. Redacting common patterns does not
guarantee that all personal data is removed. During review the same endpoint serves FAQ answers.

## Evidence and assumptions

- [Gemini model documentation](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)
  and [pricing](https://ai.google.dev/gemini-api/docs/pricing) list the selected model and
  paid-tier token prices. Recheck price and key access at activation.
- [Gemini API terms](https://ai.google.dev/gemini-api/terms) distinguish unpaid from paid API
  projects: unpaid content may be used to improve products and reviewed by humans; paid prompts
  and answers are not used to improve products, but may be logged briefly for abuse detection
  and stored in countries where Google operates. The terms do not promise Peru-only processing.
- The [Peruvian data-protection regulation](https://www.gob.pe/institucion/anpd/normas-legales/6554453-16-2024-jus)
  and its [official text](https://cdn.www.gob.pe/uploads/document/file/7568330/6426760-decreto-supremo-n-016-2024-jus-reglamento-de-la-ley-n-29733-ley-de-proteccion-de-datos-personales-publicado-nov-2024.pdf)
  require review of notice, transfer conditions and cross-border safeguards. This ADR records
  an implementation gate; it does not assert legal approval.

## Consequences

- The chatbot is LLM-first when approved and configured, with an always-available FAQ path.
- Provider retention is distinct from the backend's no-transcript-storage rule and must be
  disclosed accurately in the notice and review.
- A hash-based throttle is an ephemeral abuse-control identifier, not a durable visitor record.
  The privacy review must assess this treatment too.
- A conservative reservation can stop calls before the exact US$5 spend, but cannot exceed the
  configured cap under concurrent application requests.
- Official admission facts need source URLs and review dates; the model has no live browsing.

## Alternatives considered

- **FAQ only:** does not meet the LLM-first requirement or follow-up quality goal.
- **Live website search on every question:** adds latency, cost and prompt-injection surface.
- **Store conversation on the server:** conflicts with the no-transcript requirement.
- **Use raw IP keys or DRF's default IP throttle:** would retain a direct visitor identifier.
- **Assume redaction makes transfer harmless:** free text can still identify a person.
- **Use Gemini's unpaid tier for anonymous visitor chat:** its published data-use terms do not
  fit a public endpoint that may receive personal information.
