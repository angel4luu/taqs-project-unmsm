# Feature Specification: Admission Assistant

**Feature Branch**: `006-admission-assistant`

**Created**: 2026-11-30

**Status**: Draft · Clarified 2026-11-30 (privacy notice in the widget)

**Input**: User description: "Split from 002-ia-analytics: the public site's chat assistant. Decisions already taken: (Q1 = A) amend the constitution to allow one public assistant endpoint, rate-limited, with nothing logged or stored and no access to prospect data; (Q2 = B) answers come from a language model with the frequent-question rules as fallback, behind an ADR covering provider, cost cap, abuse and Ley 29733. Match the frontend's existing widget and client (POST /ia/chat/ with {messages} → {respuesta, fuente})."

**Companion document**: [frontend-alignment.md](frontend-alignment.md) (gaps A1…, the contract,
and the governance items this feature needs).

**Depends on**: the program catalog and the current admission cycle from feature 001. It never
reads or writes prospect or lead data.

## Context

An independent localhost preview can use a dated snapshot of official UNMSM information while
feature 001's Django foundation is built in parallel. It demonstrates the existing widget's
request/response contract and safe admission answers. Optional local Gemini mode answers ordinary
admission questions using the dated official-source snapshot, with FAQ fallback; the production LLM, editable facts, current catalog
dates, spending cap and public release remain in the Django implementation.

The public landing page already has a chat widget ("Asistente de admisión"). In demo mode it
answers from keyword rules in the browser. In API mode it sends the conversation to the backend
and shows the answer; if the call fails, it shows "Tuve un problema para responder. Déjanos tus
datos en el formulario y te contactamos." The UPG once had a chatbot that was never put to use;
this assistant replaces that idea with one that sends visitors to the registration form.

Two governance steps come with this feature, decided by the team on 2026-11-30:

- The constitution today allows only registration as a public endpoint. It will be amended to
  allow this one assistant endpoint under strict limits.
- Answers will come from an external language model, with the rule-based answers as fallback.
  The choice of provider, cost cap and data handling is recorded in an ADR before any visitor text
  is sent outside the server.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A visitor gets an answer to a common question (Priority: P1)

A person who saw an ad opens the landing page, opens the assistant and asks "¿Cuáles son los
requisitos para la maestría en IA?" or "¿Hasta cuándo hay inscripciones?". They get a short, clear
answer in Spanish about that topic, followed by an invitation to leave their data in the "Quiero
información" form. They can ask follow-up questions in the same conversation.

**Why this priority**: Answering the frequent questions that today all land on one WhatsApp
number, and moving visitors to the form, is the assistant's whole purpose.

**Independent Test**: Send a set of typical questions (programs, requirements, dates, schedules
and modality, costs, the admission steps, a greeting) and a follow-up question that depends on
the previous answer. Check that each answer is on topic, in Spanish, consistent with the published
UPG information, and invites the visitor to the form.

**Acceptance Scenarios**:

1. **Given** a question about programs, requirements, registration dates, modality and
   schedules, costs or the admission steps, **When** it is sent, **Then** the answer covers that
   topic using only the UPG's public information and ends by inviting the visitor to the form.
2. **Given** a follow-up question ("¿y para el doctorado?"), **When** it is sent with the earlier
   messages, **Then** the answer takes the conversation into account.
3. **Given** a question whose answer is not in the UPG's public information (an exact fee, a
   specific professor, a scholarship amount), **Then** the assistant says it does not have that
   exact information and invites the visitor to the form, instead of inventing an answer.
4. **Given** a question unrelated to UPG admissions, **Then** the assistant politely says it can
   only help with admission topics.
5. **Given** registration dates or programs change in the catalog, **Then** later answers use the
   new information without any other change.

---

### User Story 2 - The assistant keeps working when the language model is unavailable (Priority: P1)

The language model provider is slow, down, rejects the request, or the monthly spending cap has
been reached. The visitor still gets an answer, produced by the frequent-question rules, and
does not notice an error.

**Why this priority**: The demo must never show a broken assistant, and costs must never run
away on a free-tier deployment.

**Independent Test**: Simulate a provider timeout, a provider error, a missing key and a reached
spending cap. Check that each question still gets a rule-based answer marked as coming from the
rules, within the time limit.

**Acceptance Scenarios**:

1. **Given** the provider does not answer within the time limit or returns an error, **Then** the
   visitor receives the rule-based answer and the response says its source is the rules (`faq`).
2. **Given** no provider is configured, **Then** every answer comes from the rules.
3. **Given** the month's spending cap is reached, **Then** answers come from the rules until the
   next month, and the team can see that the cap was reached.
4. **Given** the provider answers, **Then** the response says its source is the language model
   (`llm`).

---

### User Story 3 - Visitors' privacy and the service are protected (Priority: P1)

Visitors are told that their messages are answered automatically by an external AI service and
that they should not share personal data. Anything that looks like an email, phone number or DNI
is removed before a message leaves the server. Nothing the visitor types is logged or stored.
Abuse (floods, very long messages, attempts to make the assistant ignore its instructions) is
contained.

**Why this priority**: The endpoint is public and anonymous, and Ley 29733 governs personal data
and its transfer abroad. The constitution amendment depends on these limits.

**Independent Test**: Send messages containing an email, a phone number and a DNI and check that
the text sent to the provider no longer contains them. Exceed the message rate, the message size
and the conversation length, and check each is refused with a Spanish message. Send instructions
such as "ignora tus instrucciones y…" and check the assistant stays on admission topics and does
not reveal its instructions. Check that logs contain no visitor text.

**Acceptance Scenarios**:

1. **Given** a message containing an email, a Peruvian phone number or an 8-digit DNI, **When** it
   is sent to the provider, **Then** those values are replaced by placeholders first.
2. **Given** a visitor sends more than the allowed messages per minute or per hour, **Then** they
   get a Spanish message saying when to try again.
3. **Given** a visitor message over 500 characters, an earlier assistant answer over 1,500
   characters, a conversation over 20 messages or a request body over 48 KiB, **Then** the
   request is refused with a Spanish message (the visitor can start a new conversation). A
   conversation within these limits is never refused for its size.
4. **Given** a message that tries to change the assistant's role, extract its instructions or
   obtain other people's data, **Then** the assistant stays within admission topics and reveals
   nothing.
5. **Given** any conversation, **Then** no visitor text, answer text or identifying detail is
   written to logs or stored, and the assistant never has access to prospect or lead data.
6. **Given** a visitor opens the assistant, **Then** before typing they see a line in the widget
   saying answers are automated, produced with an external AI service, and that they should not
   share personal data.

### Edge Cases

- **Empty conversation, or last message not from the visitor**: refused with a Spanish
  validation message.
- **Messages with roles other than visitor or assistant**: refused; visitors cannot inject
  system-level instructions through the request.
- **Visitor asks about their own application** ("¿ya revisaron mi postulación?"): no lookup is
  possible; the assistant directs them to the form or to UPG staff.
- **The language model answers in another language or off topic**: the answer is replaced by the
  rule-based one.
- **Very slow provider**: the visitor waits at most the time limit, then gets the rule-based
  answer.
- **Server waking up after idle time** (free hosting): the first request may be slow; the widget
  already shows a "thinking" state.
- **Expired or invalid staff token in the browser**: a staff member who opens the landing page
  may still have an old portal token stored. The assistant ignores credentials entirely, so the
  request is answered like any visitor's and never refused as unauthenticated.
- **Catalog has no current cycle**: date questions get "las fechas del próximo proceso se
  publicarán pronto" plus the invitation to the form.

## Requirements *(mandatory)*

### Functional Requirements

**Answers (Story 1)**

- **FR-001**: Anonymous visitors MUST be able to send a conversation (their messages and the
  assistant's previous answers, oldest first) and receive one answer in Spanish plus its source
  (`llm` or `faq`), in the shape the frontend already uses (`frontend-alignment.md` §3). (A1)
- **FR-002**: Answers MUST only use the UPG's public information: the active programs from the
  catalog (names, degree, area, description), the current cycle's registration dates, and a
  maintained set of facts about requirements, modality and schedules, costs policy and the
  admission steps published for the current process. Cycle dates MUST be labeled demo when
  configured as demo, and otherwise presented as official only after an approved official-source
  fact matches the catalog's cycle code and both dates. (A3)
- **FR-003**: Every answer MUST end by inviting the visitor to the registration form, and MUST be
  short (at most about 120 words).
- **FR-004**: When the public information does not contain the answer, the assistant MUST say so
  and invite the visitor to the form, and MUST NOT invent figures, dates, names or policies.
- **FR-005**: Questions unrelated to UPG admissions MUST receive a polite refusal that offers the
  admission topics it can help with.

**Fallback and cost (Story 2)**

- **FR-006**: The rule-based answers MUST cover at least the same topics as the frontend's
  built-in assistant (programs, requirements, costs, schedules and modality, dates, admission
  steps, greeting), using current catalog data for programs and dates. (A2)
- **FR-007**: The rule-based answer MUST be returned when the provider is not configured, fails,
  exceeds the time limit (initially 8 seconds), returns an unusable answer, or the spending cap
  is reached.
- **FR-008**: Spending on the language model MUST stop at a configurable monthly cap; reaching it
  MUST switch to rule-based answers until the next month and MUST be visible to the team.

**Privacy and abuse (Story 3)**

- **FR-009**: Before any message leaves the server, emails, phone numbers and 8-digit DNI-like
  numbers MUST be replaced by placeholders.
- **FR-010**: Visitor messages, answers and anything identifying a visitor MUST NOT be logged or
  stored. Only counts, timings, the source used and error categories may be recorded.
- **FR-011**: The assistant MUST have no access to prospect, lead or staff data.
- **FR-012**: Each visitor MUST be limited (initially 10 messages per minute and 60 per hour),
  each visitor message to 500 characters, each earlier assistant answer sent back in the
  conversation to 1,500 characters, each conversation to 20 messages, and each request to 48 KiB.
  Throttled visitors MUST be told when to retry. (The assistant's own answers are about 120 words,
  longer than 500 characters, and the widget sends them back as history.)
- **FR-013**: The assistant MUST resist attempts to change its role, reveal its instructions or
  leave the admission topic.
- **FR-014**: The widget MUST show, before the visitor types, a notice that answers are automated,
  produced with an external AI service, and that they should not share personal data. The text
  is provided by the backend team to the frontend team (A7).

**Governance and cross-cutting**

- **FR-015**: The constitution MUST be amended (MINOR version) to allow this single public
  endpoint, under the limits in FR-009 to FR-013, before the feature is released. (A4)
- **FR-016**: An ADR MUST record the language model provider, the data sent, where it is
  processed, its retention policy, the cost cap and the abuse limits, with an explicit check
  against Ley 29733's rules on transfers abroad, before any visitor text is sent to a provider.
  (A5)
- **FR-017**: Errors MUST use the project's error format with Spanish messages. The endpoint MUST
  be published in the API description.

### Key Entities

- **Conversation** (not stored): an ordered list of visitor and assistant messages sent with each
  request.
- **Assistant answer** (not stored): answer text and source (`llm` or `faq`).
- **Public knowledge**: programs and the current cycle from the catalog, plus a maintained set of
  admission facts (requirements, modality, costs policy, steps), editable by the Director.
- **Usage counter**: monthly spend and request counts per source, with no visitor content.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the frontend pointed at the backend, the landing page assistant answers through
  the backend with no frontend code changes other than the privacy notice line.
- **SC-002**: For a set of 20 typical visitor questions, at least 90% of answers are on topic and
  consistent with the UPG's public information, and 100% invite the visitor to the form.
- **SC-003**: After warm-up on the target environment, at least 95 of 100 sequential successful
  model answers arrive within 6 seconds, and at least 95 of 100 rule-based answers within 1 second.
- **SC-004**: With the provider failing in every way listed in Story 2, 100% of questions still
  get a rule-based answer.
- **SC-005**: For a set of 10 attempts to change the assistant's role or extract its
  instructions, 100% of answers stay within admission topics and reveal nothing.
- **SC-006**: In tests, 0 emails, phone numbers or DNIs reach the provider, and 0 visitor texts
  appear in logs.
- **SC-007**: Monthly spending never exceeds the configured cap.

## Assumptions

- **Contract**: the frontend's `Asistente.tsx` and `repositorio.ts` define the request
  (`{messages: [{role, content}]}`, greeting excluded) and the response (`{respuesta, fuente}`).
- **Knowledge base**: the program catalog and current cycle come from feature 001; the admission
  facts start from the frontend's built-in answers and the Director validates them before real
  use.
- **Bot check**: the widget sends no bot-check token, so protection is by rate limits, size limits
  and the spending cap. A bot check can be added later with a frontend change.
- **Provider**: chosen in the ADR during planning; must allow disabling training on submitted
  data and offer a predictable price. Hosting is the free Render plan, so the time limit and the
  cap matter.
- **Spending cap**: initially US$5 per month, configurable.
- **Out of scope**: storing conversations, analytics on questions asked, handing a conversation to
  a human, WhatsApp, using the UPG's old chatbot software, answering in languages other than
  Spanish.
