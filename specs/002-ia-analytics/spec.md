# Feature Specification: IA and Analytics

**Feature Branch**: `002-ia-analytics`

**Created**: 2026-11-30

**Status**: Draft

**Revised**: 2026-11-30: the public assistant moved to its own feature, `006-admission-assistant`.

**Input**: User description: "002-ia-analytics: IA and analytics module for the staff portal's 'IA y Analítica' page. Review the frontend repo (SebastianAyala201/posgrado-fisi-crm: src/lib/ia/, repositorio.ts, ia.ts, store.tsx) and match the contract it already uses (GET /ia/predictions/, GET /ia/model/, GET /reports/overview/, POST /ia/chat/) with minimal frontend changes. Follow the roadmap's 002 section. Record the frontend gaps and the open decisions (training data while 2025 Excel is unavailable, LLM use for chat under Ley 29733, role access) in a frontend-alignment.md like feature 001."

**Companion document**: [frontend-alignment.md](frontend-alignment.md). It records every gap
between the frontend and the baseline, the decision for each, and the exact response shapes the
frontend expects. Requirements cite those gap ids (G1…).

**Depends on**: feature 001 (prospects, leads, stages, notes, staff sign-in). This feature only
reads that data; it never changes a lead.

## Context

The frontend's "IA y Analítica" page, the portal dashboard and the prospect list already show:

- each open prospect's **probability of applying** (reaching *Inscrito*), its level (alta, media,
  baja) and the factors behind it
- a **forecast** for the current cycle: expected applicants and projected conversion
- the **model card**: algorithm, training data, metrics, comparison with other models, ROC curve,
  variable importance
- **history** of past admission cycles (prospects, applicants, admitted, conversion, median first
  response time) and a **projection** of how many prospects the current cycle will reach by its
  close date

The public site's **chat assistant** is specified separately in `006-admission-assistant`,
because it serves anonymous visitors, needs a constitution amendment and an ADR for the language
model, and does not depend on lead data.

Today all of this runs in the browser on demo data and a model file trained offline. The frontend
already contains the client for a real backend. **Guiding decision: as in feature 001, the
backend adopts the contract the frontend already speaks.** The UPG's real 2025 data is not yet
available (it arrives with feature 004, Excel import).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Staff prioritize prospects by their probability of applying (Priority: P1)

A staff member opens the portal. The dashboard shows the projected number of applicants for the
current cycle and how many open prospects have a high probability. The prospect list shows each
open prospect's probability and level, and the "IA y Analítica" page lists who to call first.
For any prospect, staff see the top factors that raise or lower the probability (for example
"Primera respuesta en 31 h" or "2 conversación(es) en sus primeros 14 días").

**Why this priority**: It turns the CRM from a record into a tool that tells a single overloaded
person where to spend their time, which is the project's goal of not losing prospects.

**Independent Test**: With a trained model and seeded leads, sign in, request the predictions and
check that every lead of the current cycle has an entry; that applicants show "postuló" and lost
leads "cerrado"; that open leads have a probability, level and at most 4 factors; and that the
forecast totals match the per-lead values.

**Acceptance Scenarios**:

1. **Given** an open lead created more than 14 days ago, **When** staff request predictions,
   **Then** it has a probability between 0 and 1, a level (`alta` ≥ 0.40, `media` ≥ 0.20, `baja`
   below), and up to 4 factors with direction and weight.
2. **Given** an open lead created less than 14 days ago, **Then** its probability is marked
   provisional and is pulled toward the historical application rate in proportion to how much of
   the 14 days has passed.
3. **Given** a lead in *Inscrito* or later, **Then** it shows probability 1 and level "postuló";
   **given** a *No convertido* lead, probability 0 and level "cerrado"; neither has factors.
4. **Given** the current cycle's leads, **Then** the forecast reports total prospects, current
   applicants, open leads, expected applicants from open leads, projected applicants, projected
   conversion (%) and open leads per level, consistent with the per-lead values.
5. **Given** staff add a note or move a lead, **When** predictions are requested again, **Then**
   the lead's probability reflects the new data.
6. **Given** no model has been trained yet, **When** predictions are requested, **Then** the
   portal receives a clear Spanish message and keeps working without the IA figures.

---

### User Story 2 - The Director reviews model quality, history and projection (Priority: P1)

The Director opens "IA y Analítica" and sees which model is in use and how good it is: training
and test data (cycles, size, application rate, and whether the data is real or synthetic),
accuracy, precision, recall, F1, ROC AUC, confusion matrix, ROC curve, comparison with a second
model and with a naive baseline, and the most important variables. They also see each past
cycle's results next to the current one, and a projection of how many prospects the current
cycle will have at its close date based on the pace of earlier cycles.

**Why this priority**: The Director must be able to trust and explain the numbers (the course
asks for an explainable model), and the history replaces the Excel comparisons done by hand.

**Independent Test**: Request the model card and the overview. Check that every metric is
present and consistent with the confusion matrix, that the baseline comparison is included, that
the data origin is stated, and that the history has one row per cycle with the current one
flagged.

**Acceptance Scenarios**:

1. **Given** a trained model, **When** the model card is requested, **Then** it contains
   version, training time, algorithm, objective, window (14 days), data (training and test
   cycles, size, application rate, origin), decision threshold, metrics, confusion matrix,
   comparison (chosen model, an alternative model and the baseline), ROC curve points, variable
   importance with Spanish labels, and the model parameters.
2. **Given** past and current cycles, **When** the overview is requested, **Then** the history
   lists each cycle with prospects, applicants, admitted, conversion (%) and median first-response
   hours, and marks the current cycle as in progress.
3. **Given** the current cycle has registration dates and at least one earlier cycle has data,
   **Then** the projection reports calendar progress (%), prospects today, the historical
   fraction of prospects usually registered by this point, expected prospects at close, and the
   close date. **Given** there is no earlier cycle, **Then** expected prospects at close is empty
   and the rest still shows.
4. **Given** the data is synthetic, **Then** the model card and history say so, so nobody
   mistakes them for UPG results.

---

### User Story 3 - The team trains and publishes a new model version (Priority: P2)

A team member responsible for the model runs the training on the closed cycles' data. The run
builds the same features the portal explains, trains the chosen algorithm and an alternative,
evaluates both on a held-out cycle against a naive baseline, and publishes a new model version
only if it beats the baseline. Predictions switch to the new version without downtime. When real
2025 data arrives (feature 004), the same run retrains on it.

**Why this priority**: Without training there is no model; but it runs a few times per semester,
not daily, so it comes after the read paths.

**Independent Test**: Run the training on seeded closed cycles. Check that a new version appears
in the model card, that predictions use it, that a run whose model does not beat the baseline is
rejected and leaves the previous version active, and that a dry run reports metrics without
publishing.

**Acceptance Scenarios**:

1. **Given** at least two closed cycles with leads, **When** training runs, **Then** the most
   recent closed cycle is the test set, the earlier ones the training set, and the new version is
   published with its metrics.
2. **Given** the new model's ROC AUC does not beat the baseline's on the test set, **Then** it is
   not published and the run reports why.
3. **Given** a dry run, **Then** metrics are reported and nothing is published.
4. **Given** fewer than two closed cycles or too few applicants to evaluate, **Then** training
   stops with a clear message.
5. **Given** a published model, **Then** older versions are kept and the active one can be
   identified.

### Edge Cases

- **No trained model**: predictions and the model card return a Spanish "model not available"
  error; the portal already handles it (it hides the IA figures). The overview still works.
- **Lead without program ("Por definir")**: treated as the "orientación" category in the
  features, as the portal does.
- **Lead with no contact yet**: hours to first response grow with time, capped at the 14-day
  window, until the first contact.
- **Leads created before the model's first cycle, or in a channel or program the model never
  saw**: still predicted; unknown categories contribute nothing.
- **Anonymized prospect**: still predicted and counted (features contain no personal data).
- **Current cycle without registration dates**: the projection is empty; history still shows.
- **Training while staff are using predictions**: the switch to the new version is atomic; a
  request sees either the old or the new version, never a mix.
- **Corrections in the stage history** (001 FR-018): excluded when deciding whether a lead
  applied.

## Requirements *(mandatory)*

### Functional Requirements

**Predictions (Story 1)**

- **FR-001**: Signed-in staff MUST be able to get, in one response, a prediction for every lead
  of the current cycle, keyed by the lead's identifier, plus the cycle forecast. (G2, G4)
- **FR-002**: The prediction target MUST be "the lead reaches *Inscrito* or a later stage"
  (an applicant, *postulante*). (G5)
- **FR-003**: Features MUST be exactly those the portal explains (G6):
  - channel, program (none → "orientación") and preferred contact method, as categories
  - whether the prospect left a message, whether they accepted promotions
  - hours from creation to first contact (log scale), capped at the 14-day window
  - number of contacts (notes other than internal) in the first 14 days, capped at 4

  No name, email, phone or free text MUST be used as a feature.
- **FR-004**: Leads in *Inscrito* or later MUST return probability 1 and level `postuló`; *No
  convertido* leads probability 0 and level `cerrado`; both with no factors. (G7)
- **FR-005**: Open leads MUST return a probability rounded to 3 decimals, a level (`alta` ≥ 0.40,
  `media` ≥ 0.20, otherwise `baja`), and up to 4 factors: the features with the largest absolute
  contribution of at least 0.08, excluding categories the lead does not have, each with a Spanish
  label, a direction (`sube` or `baja`) and a weight. (G7)
- **FR-006**: Leads younger than 14 days MUST be marked provisional, and their probability MUST be
  blended with the training application rate in proportion to elapsed days ÷ 14. (G7)
- **FR-007**: For the same model and the same lead data, the backend's probability, level and
  factors MUST equal what the portal's built-in model code computes, so demo mode and API mode
  agree. (G6)
- **FR-008**: The forecast MUST report: prospects, current applicants, open leads, expected
  applicants from open leads (1 decimal), projected applicants (rounded), projected conversion
  (% with 1 decimal) and open leads per level. (G4)

**Model card and training (Stories 2, 3)**

- **FR-009**: Signed-in staff MUST be able to get the active model card with the fields listed in
  Story 2 scenario 1, in the shape the portal reads. (G3)
- **FR-010**: The team MUST be able to train a model from the closed cycles' leads, evaluating the
  chosen algorithm (an explainable linear model), an alternative model and a naive baseline on
  the most recent closed cycle. A dry-run mode MUST report metrics without publishing. (G9)
- **FR-011**: A model MUST be published only if its ROC AUC on the test cycle beats the
  baseline's. Published versions MUST be kept, exactly one MUST be active, and the switch MUST
  be atomic. (G9)
- **FR-012**: The model card MUST state where the training data came from (real UPG data or
  synthetic data calibrated on UPG figures). (G8)
- **FR-013**: Until real 2025 data is imported (feature 004), the past cycles 2025-II, 2026-I
  and 2026-II MUST be created as synthetic demo leads (about 1,000 per cycle, with stage history
  and contact notes) calibrated on the UPG's figures (application rate 24–27 %, median first
  response about 32 hours). Training, history and projection MUST read cycles from the same lead
  data, whatever their origin, so importing real data and retraining needs no other change. The
  synthetic data MUST only be created where demo data is allowed. (G8)

**History and projection (Story 2)**

- **FR-014**: Signed-in staff MUST be able to get an overview with one history row per admission
  cycle that has leads (prospects, applicants, admitted, conversion %, median first-response
  hours), the current cycle flagged as in progress. Conversion and response times MUST follow the
  indicator definitions in `domain-model.md` §8 (corrections excluded). (G10)
- **FR-015**: The overview MUST include a projection for the current cycle: calendar progress
  (%), prospects today, the average fraction of their final prospects that earlier cycles had
  registered by the same point of their registration calendar, expected prospects at close
  (empty when no earlier cycle exists) and the registration close date. (G11)

**Access and cross-cutting**

- **FR-016**: Predictions, model card and overview MUST be available to both staff roles
  (`personal` and `director`) and refused to anyone else, following 001's role matrix. (G13)
- **FR-017**: Response field names and values MUST match the frontend contract in
  `frontend-alignment.md` §3 (including its Spanish field names), so the portal needs no changes
  for these screens. (G1)
- **FR-018**: Errors MUST use the project's error format with Spanish messages. Personal data MUST
  NOT appear in logs, errors or the model artifact.
- **FR-019**: The contract MUST be published in the API description with the rest of the API.

### Key Entities

- **Model version**: one trained model. Version, training time, algorithm, objective, window,
  feature list and parameters, decision threshold, training and test data description (cycles,
  size, application rate, origin), metrics, confusion matrix, comparison, ROC curve, variable
  importance with Spanish labels, active flag.
- **Lead prediction** (computed, not stored): probability, level, provisional flag, factors.
- **Cycle forecast** (computed): the totals in FR-008.
- **Cycle summary** (computed): one history row per admission cycle.
- **Cycle projection** (computed): the fields in FR-015.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: With the frontend pointed at the backend, the dashboard, the prospect list's
  probability column and the "IA y Analítica" page show real model output with no console errors
  and no frontend code changes for these screens.
- **SC-002**: For identical model and lead data, 100% of predictions match the portal's built-in
  model (probability within 0.001, same level and same factors).
- **SC-003**: The published model beats the naive baseline on the held-out cycle (ROC AUC at least
  0.05 higher), and its card shows every metric needed to explain it.
- **SC-004**: Predictions for a full cycle (about 1,000 leads) load in under 2 seconds on a warm
  server, and the overview in under 1 second.
- **SC-005**: Training on three cycles of about 1,000 leads each completes in under 2 minutes and
  never leaves the system without an active model once one exists.
- **SC-006**: 100% of unauthenticated requests to predictions, model card and overview are
  refused.

## Assumptions

- **Contract**: the frontend's `repositorio.ts`, `tipos.ts`, `modelo.ts` and `modelo.json` define
  the shapes. Unlike 001, these endpoints use the frontend's Spanish field names, because the
  frontend has no translation layer for them (G1).
- **Model**: logistic regression (explainable, matches the portal's built-in code) compared with a
  random forest and a baseline, as the frontend's model file already shows.
- **Prediction freshness**: computed on request from current lead data; no nightly batch.
- **Roles**: both staff roles see IA figures, consistent with 001 (the frontend does not restrict
  them). Director-only views can come later.
- **The portal's old `/portal/ia/` page** uses a separate rule-based demo and is not linked from
  the navigation. It is out of scope (G14).
- **Volume**: about 1,000 leads per cycle, 3–4 cycles for training.
- **Synthetic history**: the three synthetic past cycles are demo data. Staging holds demo data
  only (constitution), and feature 004 replaces them with real data, after which the model is
  retrained.
- **Out of scope**: the public chat assistant (feature 006), model retraining on a schedule, per-program or per-channel report filters
  (the portal computes them from the lead list), real 2025 data (004), WhatsApp or Meta
  integrations, using the UPG's existing chatbot software.
