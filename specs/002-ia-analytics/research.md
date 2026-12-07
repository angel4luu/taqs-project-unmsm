# Research: IA and Analytics (002)

**Date**: 2026-12-06 · **Plan**: [plan.md](plan.md) · **Spec**: [spec.md](spec.md)

Each item closes one question the Technical Context left open. References: `G…` = gap ids in
[frontend-alignment.md](frontend-alignment.md); `FR-…`/`SC-…` = [spec.md](spec.md).

## R1. Where predictions are computed

- **Decision**: Predictions run in plain Python (`math.exp`, lists) from the parameters stored in
  the active model version: `media`, `desviacion`, `coeficientes`, `intercepto`. scikit-learn is
  only used by the training command. No pickled estimator is stored or loaded.
- **Rationale**: The frontend's `modelo.ts` computes
  `sigmoid(intercepto + Σ coef·(v − media)/desviacion)` from the same JSON. If the backend uses
  the same formula on the same numbers, parity (FR-007, SC-002) holds by construction, and the
  per-feature contributions it needs for the factors come out of the same loop. Pickle files are
  unsafe to load and tied to library versions. A loop over 22 features for about 1,000 leads
  takes milliseconds (SC-004).
- **Alternatives considered**: (a) Store a joblib pickle and call `predict_proba`. Rejected:
  still needs a separate contribution calculation for the factors, ties the stored data to the
  scikit-learn version, and loading a pickle is a code-execution risk. (b) numpy vectorization.
  Rejected: no measurable gain at this volume, and plain floats make it easier to match the
  JavaScript arithmetic exactly.

## R2. Model storage and the atomic switch

- **Decision**: New model `ia.ModelVersion` (bigint id): `version` (unique, `YYYYMMDD-HHMM`
  UTC), `trained_at`, `card` (JSONField with the whole `GET /ia/model/` document), `is_active`,
  `created_at`. A partial unique constraint allows only one row with `is_active=True`.
  `ia.services.publish_model(card)` runs in one transaction: it locks the active row
  (`select_for_update`), clears its flag, and inserts the new row as active. Older rows are kept
  and never edited apart from that flag.
- **Rationale**: The card is produced once by training and read whole by the API (G3), so a
  JSON document avoids mapping 40+ nested fields into columns that nothing queries. The
  constraint plus one transaction gives FR-011's "exactly one active, atomic switch": a request
  reads either the old or the new row, never a mix. Exposing the card as stored keeps the
  response identical to what training wrote.
- **Alternatives considered**: (a) A model file on disk or in the repository. Rejected: Render's
  disk is ephemeral, and a file switch is not transactional. (b) Normalized columns for metrics.
  Rejected: no query needs them (V. MVP simplicity).

## R3. New dependency: scikit-learn

- **Decision**: Add `scikit-learn` (which brings `numpy`, `scipy`, `joblib`, `threadpoolctl`) to
  the main dependencies. Use `StandardScaler` + `LogisticRegression` (published model),
  `RandomForestClassifier` (comparison only), and `roc_auc_score`, `roc_curve`,
  `confusion_matrix` and the precision/recall/F1 functions for the metrics. Fixed `random_state`
  so a training run is reproducible.
- **Rationale**: The constitution (V) requires every new dependency to be justified. The spec
  needs a second model (random forest) and standard metrics (FR-010, G9); writing a random forest
  and a ROC curve by hand would be more code and more risk than one well-known library. The
  frontend's model card already says "Regresión logística (scikit-learn)". Training runs as a
  management command inside the same Docker image (a one-off Render job), so the library must
  be in the image; the web process never imports it (R1), so request memory is unaffected. The
  image grows by about 100 MB.
- **Alternatives considered**: (a) Logistic regression by hand with numpy and no random forest.
  Rejected: drops a spec requirement (comparison model). (b) An optional `ml` dependency group
  installed only in a separate training image. Rejected: a second image and build for a command
  that runs a few times per semester (V).

## R4. Training data split, threshold and the publish gate

- **Decision**:
  - Eligible cycles: every admission cycle other than the current one whose leads exist,
    ordered by `registration_opens`. At least two are required; the most recent is the test
    set, the rest the training set (Story 3 scenario 1).
  - Target: the lead *applied* (R6).
  - Each set needs at least 30 applicants and 30 non-applicants, or the run stops with a clear
    message (Story 3 scenario 4).
  - Features are computed with the same function the predictions use (R5), with "now" set to
    the lead's 14-day cut-off, so training sees what a staff member would see on day 14.
  - Decision threshold (`umbral`): the value on the training set that maximizes F1, rounded to
    2 decimals. The test metrics and confusion matrix use it.
  - Baseline: every lead gets the training application rate; ROC AUC 0.5, and the
    accuracy/precision/recall/F1 that result from predicting "no" for everyone (the shape in the
    frontend's file).
  - Publish only if the logistic regression's test ROC AUC ≥ baseline ROC AUC + 0.05 (SC-003,
    stricter than FR-011's "beats"). Otherwise the run reports both values and exits with an
    error, leaving the active model untouched. `--dry-run` prints the card and never publishes.
  - ROC curve: at most 25 points (as many as the frontend's file), taken at evenly spaced
    thresholds, always including (0,0) and (1,1).
  - Importance: the 22 standardized coefficients, rounded to 3 decimals and sorted by absolute
    value, each with the fixed Spanish label (copied from the frontend's `modelo.json`). All 22
    are listed because the frontend reads factor labels from this list.
- **Rationale**: A held-out later cycle is how the model will be used (train on the past, predict
  the next cycle). An F1-optimal threshold on the training data avoids tuning on the test set.
  Minimum class counts keep the metrics meaningful.
- **Alternatives considered**: Random k-fold split (rejected: leaks the future into training);
  a fixed 0.5 threshold (rejected: with a 25 % positive rate it predicts almost nobody).

## R5. Feature computation and parity with `modelo.ts`

- **Decision**: `ia.features.vector(lead_facts, now)` returns the 22 values in contract order
  (frontend-alignment §3), following `modelo.ts` line by line:
  - `cut = min(created_at + 14 d, now)`
  - hours = `first_contacted_at − created_at` when the first contact happened by `cut`,
    otherwise `cut − created_at`, never below 0; the feature is `log1p(min(hours, 336))`
  - contacts = notes with kind in `CONTACT_NOTE_KINDS` (not internal notes) whose `created_at`
    is between `created_at` and `cut`, capped at 4
  - program code outside the seven known programs, or no program → `orientacion`
  - `dejo_mensaje = message.strip() != ""`; `acepta_promociones = prospect.promo_opt_in`
  - unknown channel or contact method → all zeros for that group
  - factor texts, the 0.08 threshold, the top 4, levels 0.40/0.20 and the provisional blend
    `w·p + (1 − w)·tasa_entrenamiento` with `w = max(days, 0)/14`, copied verbatim
  - rounding uses JavaScript's `Math.round` semantics (`floor(x + 0.5)`), not Python's
    half-to-even `round()`, for probability (3 dec), weight (2 dec) and hours.
- `ia.predictions.prediction_facts(cycle)` loads, in one query, each lead's `public_id`, `stage`,
  `channel`, program code, `preferred_contact`, whether `message` is non-empty,
  `promo_opt_in`, `created_at`, `first_contacted_at`, and the contact-note timestamps within the
  first 14 days (`ArrayAgg` with a filter). No name, email, phone or message text leaves the
  query (FR-003, FR-018).
- **Parity test** (SC-002): the frontend's `modelo.json` is copied to
  `apps/ia/tests/fixtures/frontend_model.json`, and `frontend_cases.json` holds about 15 leads
  with the outputs `modelo.ts` produces for them (probability, level, provisional flag,
  factors). The cases are computed once by running `modelo.ts` with Node and are kept in the
  repository, so CI does not need Node. They cover: each closed level, provisional and mature
  leads, no contact yet, contact after day 14, internal notes, more than 4 contacts, no program,
  unknown program, empty or whitespace message, and a factor text for each special case.
- **Rationale**: SC-002 asks for an exact match. Porting the code and testing it against the
  frontend's own outputs is the only way to prove it.
- **Alternatives considered**: Running Node in CI (rejected: a second toolchain for one test).

## R6. "Applied" and "reached a stage" with corrections

- **Decision**: New read helper in `leads.selectors`: a lead *reached* stage S when it has a
  non-correction transition into S or a later funnel stage that the next transition does not
  correct (a correction is the new transition back, flagged `is_correction`, 001 FR-018).
  *Applied* = reached `enrolled`; *admitted* = reached `admitted`. It is implemented as a
  queryset annotation (window function `LEAD(is_correction)` over each lead's transitions
  ordered by `created_at`, then `Exists`), so history and training share one definition.
- **Rationale**: `domain-model.md` §8 counts stages "reached, corrections excluded". With the
  001 correction model, the undone transition itself is not flagged, so "exclude rows with
  `is_correction`" alone would still count an undone move to *Inscrito*. The rule belongs to
  `leads`, which owns the funnel; `ia` and `reporting` both read it (both may import `leads`,
  overview §6).
- **Predictions** keep the frontend's rule (current stage): enrolled or later → `postuló`, lost
  → `cerrado` (G7, FR-004). A lead that applied and later went to *No convertido* shows
  `cerrado` in predictions and still counts as an applicant in history and training, exactly as
  the frontend does.
- **Alternatives considered**: Python loop over prefetched transitions (works, but every caller
  would re-implement it); current stage only (wrong for lost-after-applying leads, the very case
  the Director wants counted).

## R7. Synthetic past cycles (G8, FR-013)

- **Decision**:
  - New management command `leads/management/commands/seed_demo_history.py`, gated by
    `DEMO_DATA_ALLOWED` like `seed_demo_data`. It creates (or reuses) cycles 2025-II, 2026-I and
    2026-II with registration dates in the past, and about 1,000 leads per cycle.
  - It calls a new leads service, `leads.services.insert_historical_leads(records)`, which
    inserts prospects, leads, stage transitions and notes with their historical timestamps in
    one transaction, using `bulk_create`. The service validates every record (allowed
    transitions in order, loss reason on LOST, consent present) through the same domain rules as
    `change_stage`, and it is written so feature 004's Excel import can reuse it.
  - Historical timestamps: `created_at` is `auto_now_add`, so the service inserts the rows and
    then sets `created_at` (and `first_contacted_at`) on exactly the rows it inserted, inside the
    same transaction, before commit. Rows that exist before the call are never touched, so the
    append-only rule holds (no stored history is ever changed). Each lead's transition and note
    timestamps must be strictly increasing and not before the lead's `created_at`; the service
    rejects records that break this, so "the next transition" (R6) is always well defined.
  - Origin marker: a new `CreatedVia.SYNTHETIC = "synthetic", "Datos sintéticos (demo)"` on
    each synthetic lead (field max length 10 fits). Training sets the card's `datos.origen` to
    "sintético calibrado con las cifras de la Unidad de Posgrado" when any training or test lead
    is synthetic, otherwise "datos reales de la Unidad de Posgrado". History rows get an extra
    boolean `sintetico` (R9).
  - Calibration: a fixed random seed (default 2026, `--seed`); a hidden score with hand-set
    effects (contacts in 14 days and a fast first response raise the chance of applying;
    "orientación" lowers it; referral raises it) plus noise. The leads with the highest
    scores, exactly `round(rate × n)` of them, become applicants, so the application rates
    are 24.1 %, 26.2 % and 26.8 % up to rounding at any cycle size; first response
    log-normal with a median about 32 h; about 60 % of applicants admitted (149/241, 174/262,
    151/268 in `historico-demo.json`). Non-applicants end in LOST with a reason, so closed cycles
    have no open leads. Synthetic prospects use `@example.invalid` emails and fake phone numbers
    in a reserved range, with consent recorded as demo.
  - Idempotent: a cycle that already has leads is skipped with a message; `--dry-run` reports
    what it would create (Technology Stack: data loads are idempotent with a dry run).
- **Rationale**: Q3 = A (G8) puts synthetic history in the same tables as real leads, so training,
  history and projection have one code path, and 004 replaces it with real rows. Running every
  record through funnel validation keeps synthetic data inside the domain rules, so it cannot
  produce impossible histories. The `CreatedVia` value is the smallest marker that survives in
  the data itself, so the card and the history can say "synthetic" (Story 2 scenario 4) without
  a separate settings list that could drift.
- **Alternatives considered**:
  - 3,000 calls to `register_lead` + `change_stage`. Rejected: every row would get today's
    timestamp; changing them afterwards edits append-only history; and it is too slow
    for SC-005-scale data.
  - A setting that lists synthetic cycle codes. Rejected: it drifts from the data, and a cycle
    could mix synthetic and imported leads.
  - A new `AdmissionCycle.is_synthetic` flag. Rejected for the same reason: origin belongs to
    the lead.
  - Putting the seed in `apps/ia`. Rejected: it writes leads; seeds of lead data live in `leads`
    (as `seed_demo_data`), and `ia` must not write to `leads` (the spec says 002 only reads).

## R8. History and projection (reporting app)

- **Decision**: Create `apps/reporting` as planned in overview §6 (`reporting → leads, catalog,
  core`). `reporting.selectors`:
  - `cycle_history()`: one row per admission cycle with at least one lead, ordered by
    `registration_opens`: `interesados` = leads created; `postulantes` = applied (R6);
    `admitidos` = reached admitted (R6); `conversion = round_half_up(postulantes / interesados ×
    100, 1)`; `mediana_horas_primera_respuesta` = median of `first_contacted_at − created_at` in
    hours (1 decimal) over leads with a first contact, null if none (PostgreSQL
    `percentile_cont(0.5)`); `vigente` = `cycle.is_current`; `sintetico` = all its leads are
    synthetic.
  - `current_projection(today)`: null when there is no current cycle (registration
    dates are required on every cycle, so a current cycle always has them). Otherwise `avance_calendario = clamp((today −
    opens) / (closes − opens), 0, 1) × 100` (1 decimal); `interesados_hoy` = current cycle
    leads; `fraccion_historica_a_esta_fecha` = for each earlier cycle with dates and leads, the
    share of its leads created by the same fraction of its own calendar, averaged (3 decimals);
    `interesados_esperados_al_cierre = round(interesados_hoy / fraction)` when there is an
    earlier cycle and the fraction is above 0, else null; `cierre_inscripciones` = the close date.
  - Leads created after a cycle's close still count in that cycle's total (they belong to it).
- **API**: `reporting/api/` with `GET /api/v1/reports/overview/` (staff, both roles). The
  overview works without a trained model (Edge Cases).
- **Rationale**: Overview §6 already assigns per-cycle reports to `reporting`; keeping it out of
  `ia` stops `ia` from growing into a reports module and matches the roadmap. Database
  aggregation keeps it under SC-004's 1 second.
- **Alternatives considered**: Put the overview in `ia` (rejected: contradicts overview §6);
  cache the overview (rejected: not needed at this volume).

## R9. Contract details and the Spanish-name exception (G1)

- **Decision**:
  - The three responses use the frontend's Spanish field names and values exactly
    (frontend-alignment §3). `api-guidelines.md` gets a short "Documented exceptions" entry: the
    IA and reports responses (002) use Spanish names because the frontend client has no mapping
    layer for them.
  - Additive fields allowed by the contract: history rows add `sintetico` (boolean). The
    frontend ignores unknown fields; this is recorded as G16 in frontend-alignment.
  - Leads are keyed by `public_id` (G4). `provisional` is present only for open leads; closed
    and applied leads omit it, as `modelo.ts` does.
  - No active model → `503` with new error code `model_unavailable`, Spanish message "El modelo
    de predicción aún no está disponible." (G15). Applies to predictions and the model card; the
    overview never needs it. The code is added to `ERROR_CODES` and the 001 contract's enum.
  - Serializers: a `drf-spectacular` schema is declared with plain serializers for the fixed
    objects, and `{"type": "object", "additionalProperties": PredictionSerializer}` for the
    `leads` map. Views return dicts built by the selectors; serializers are for the schema and
    output shaping only.
- **Rationale**: Constitution I: the frontend's client is the reference contract. A dedicated
  error code lets the portal and tests tell "no model" apart from a server failure.
- **Alternatives considered**: An English API with a request to the frontend to map it (rejected
  in G1); returning `200` with `null` (rejected: the frontend expects an error and hides the
  figures).

## R10. Fixing the 006 isolation test

- **Decision**: `apps/ia/tests/test_privacy.py::test_ia_code_imports_no_lead_or_account_module`
  currently scans every module in `apps/ia`. 002 must read leads from `apps/ia` (overview §6
  allows `ia → leads`). All lead access in 002 goes into three new modules: `predictions.py`
  (facts query, scoring, forecast), `training.py` (dataset and fit) and the `train_model`
  command. `selectors.py` and `services.py` only gain lead-free functions (`active_model()`,
  `publish_model()`), and card validation lives in the lead-free `model_card.py`, so the
  assistant modules do not load lead code even indirectly. The test keeps scanning every other module, so the assistant (`faq.py`,
  `providers.py`, `redaction.py`, `throttles.py`, `selectors.py`, `services.py`, `api/`) still
  never imports `apps.leads`, `apps.intake` or `apps.accounts`; a second assertion checks that
  the chat view module does not import the three new modules. The existing query-capture test
  (a chat request touches no leads table) stays as the runtime guarantee (constitution IV).
- **Rationale**: Keeps 006's privacy promise testable while letting 002's modules in the same
  app read lead data, as the architecture intends.
- **Alternatives considered**: A separate `apps/predictions` app (rejected: overview §6 and the
  roadmap put 002's IA in `apps/ia`); deleting the test (rejected: loses the guard).

## R11. Performance

- **Decision**: Predictions: one query for the facts (R5), Python scoring, no N+1. Overview: one
  aggregate query per section. Budget tests marked `@pytest.mark.slow`: 1,000 leads predicted in
  under 2 s, overview under 1 s (SC-004); training on 3 × 1,000 leads under 2 minutes (SC-005).
- **Rationale**: Matches the volumes in the spec (about 1,000 leads per cycle).
- **Alternatives considered**: Caching predictions (rejected: they must reflect the latest note
  or stage change, Story 1 scenario 5).
