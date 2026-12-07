# Tasks: IA and Analytics

**Input**: `specs/002-ia-analytics/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`,
`contracts/openapi.yaml`, `quickstart.md`, `frontend-alignment.md`).

**Prerequisite**: `main` at `88d0dc9` or later (001 and 006 merged, `apps/ia` exists).

**Tests**: Constitution III and the user's request: domain-rule tests are written first and must
be seen failing before the implementation task that follows them; every endpoint gets contract
tests for 200, 401, 403 and (IA routes) 503. Tests run on the Compose PostgreSQL.

**Format**: `[P]` = may run in parallel with neighbouring `[P]` tasks (different files, no
unfinished dependency). `[US1]` predictions (P1), `[US2]` model card, history and projection
(P1), `[US3]` training and synthetic history (P2). Paths are relative to the repository root.
Research ids (R1–R11) point to `research.md`; DM § to `data-model.md`.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Dependency, new app, error code, and the 006 test adjustment.

- [ ] T001 Add `scikit-learn` to `[project] dependencies` in `pyproject.toml` and refresh `uv.lock` (`uv lock`); rebuild the `web` image and confirm `python -c "import sklearn"` works in the container. Do not import scikit-learn from any module loaded by a web request (R1, R3).
- [ ] T002 [P] Create the `apps/reporting/` app (`__init__.py`, `apps.py` with `ReportingConfig`, label `reporting`, `selectors.py`, `api/__init__.py`, `api/serializers.py`, `api/views.py`, `api/urls.py`, `tests/__init__.py`), register `apps.reporting` in `config/settings/base.py`, and include `apps.reporting.api.urls` under `/api/v1/` in `config/urls.py` (empty urlpatterns for now). It may import only `leads`, `catalog` and `core` (overview §6).
- [ ] T003 [P] Write tests in `apps/core/tests/test_exceptions.py` for a new `ModelUnavailable` exception: status 503, code `model_unavailable`, message `"El modelo de predicción aún no está disponible."`, 001 envelope with `request_id`; observe them fail.
- [ ] T004 Implement `ModelUnavailable` in `apps/core/exceptions.py` (pattern of `ServiceUnavailable`), add `"model_unavailable"` to `ERROR_CODES` in `apps/core/api/serializers.py`, and add it to the error-code enum in `specs/001-frontend-integration-api/contracts/openapi.yaml`; T003 and the existing 001/006 contract tests pass.
- [ ] T005 [P] Narrow `test_ia_code_imports_no_lead_or_account_module` in `apps/ia/tests/test_privacy.py` per R10: exclude only `apps/ia/predictions.py`, `apps/ia/training.py` and `apps/ia/management/commands/train_model.py` from the scan, and add an assertion that `apps/ia/api/views.py` (the chat view module) does not import `apps.ia.predictions` or `apps.ia.training`; the 002 views go in a separate `apps/ia/api/analytics_views.py`. Keep the query-capture test unchanged. The suite still passes.

**Checkpoint**: Project imports, `reporting` is registered, `model_unavailable` exists, all 006 tests pass.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Shared rules every story reads: reached stage, synthetic origin, model storage and the feature vector.

### Reached stage (R6, DM §2.1)

- [ ] T006 [P] Write `apps/leads/tests/test_reached.py` for `leads.selectors.with_reached(queryset)` annotating `applied` and `admitted`: straight path to admitted (both true); applied then lost (applied true, admitted false); move to enrolled undone by a correction (applied false); enrolled → exam with exam undone (applied true); a lead with only its creation transition (both false); no N+1 (one query for 20 leads). Build histories through `leads.services.change_stage` and the 001 correction path where it exists, otherwise factories. Observe failures.
- [ ] T007 Implement `with_reached(queryset)` in `apps/leads/selectors.py`: "a lead reached stage S when it has a transition with `is_correction = False` into S or a later funnel stage (`enrolled < exam < interview < admitted`), and the next transition of that lead (by `created_at`) is not a correction". Use a window function (`django.db.models.functions.Lead("is_correction")`, imported under an alias to avoid clashing with the `Lead` model, over transitions partitioned by lead, ordered by `created_at`; timestamps within a lead are strictly increasing, enforced for historical inserts by T042, and real transitions are written by separate `change_stage` calls) in a subquery plus `Exists`; T006 passes.

### Synthetic origin (R7, DM §1.2)

- [ ] T008 Add `SYNTHETIC = "synthetic", "Datos sintéticos (demo)"` to `CreatedVia` in `apps/leads/domain.py` and generate the reversible choices-only migration `apps/leads/migrations/0002_createdvia_synthetic.py`; `makemigrations --check` is clean. Do not expose `created_via` in any API serializer.

### Model storage (R2, DM §1.1)

- [ ] T009 [P] Write `apps/ia/tests/test_publish.py`: `publish_model(card)` inserts a `ModelVersion` with `is_active=True` and deactivates the previous one in one transaction; a second publish keeps both rows, only the newest active; inserting a second active row directly raises `IntegrityError` (constraint `one_active_model`); `active_model()` returns `None` with no rows and the active row otherwise; an invalid card (see T011) raises `ValueError` and leaves the active model unchanged; the previous row's `card` is unchanged after a publish. Use `transaction=True` tests with `serialized_rollback=True` where needed. Observe failures.
- [ ] T010 Add `ModelVersion` to `apps/ia/models.py`: `id` BigAutoField; `version` CharField(max_length=13, unique=True) "`YYYYMMDD-HHMM` in UTC"; `trained_at` DateTimeField; `card` JSONField; `is_active` BooleanField(default=False) with partial `UniqueConstraint(fields=["is_active"], condition=Q(is_active=True), name="one_active_model")`; `created_at` auto_now_add; `ordering = ["-trained_at"]`; Spanish verbose names ("versión del modelo"). Migration `apps/ia/migrations/0003_modelversion.py`, reversible, with a RunPython that grants the Director group `view_modelversion` (pattern of `apps/ia/migrations/0002_assistantusage.py`).
- [ ] T011 Implement `validate_card(card)` in a new lead-free module `apps/ia/model_card.py` (imports only `apps.ia.features`; never `training.py`, `predictions.py`, `apps.leads` or scikit-learn): all 12 top-level keys present; `parametros.variables` equals the 22 names in contract order; `media`, `desviacion`, `coeficientes` have 22 numbers each; every `desviacion` > 0; `ventana_dias == 14`; `0 ≤ umbral ≤ 1`; metrics in [0, 1]; `importancia` lists all 22 variables with a label; `comparacion` has exactly one `elegido`; `vn + fp + fn + vp == datos.prueba.n`. Raise `ValueError` with the first problem. Define the 22-name `FEATURES` tuple in `apps/ia/features.py` and import it here. Add `model_card.py` to the modules the T005 scan keeps checking.
- [ ] T012 Implement `publish_model(card) -> ModelVersion` in `apps/ia/services.py` (validate with `apps.ia.model_card.validate_card`, then in one `transaction.atomic()`: `select_for_update` the active row, set it inactive, insert the new active row with `version`/`trained_at` from the card) and `active_model() -> ModelVersion | None` in `apps/ia/selectors.py`. Neither module imports `apps.leads`. T009 passes.
- [ ] T013 [P] Register a read-only `ModelVersion` admin in `apps/ia/admin.py`: list `version`, `trained_at`, `is_active`, ROC AUC from the card; no add, change or delete permission; test in `apps/ia/tests/test_admin.py`.

### Feature vector and parity fixtures (R5, DM §2.3)

- [ ] T014 Create the parity fixtures: copy the frontend's `src/lib/ia/modelo.json` (commit `577713f`) to `apps/ia/tests/fixtures/frontend_model.json`; clone the frontend at commit `577713f` into the scratchpad (outside this repository, not committed) and write a throwaway script run with `npx tsx` that imports `predecir` from `src/lib/ia/modelo.ts` (it needs `src/lib/domain/catalogos.ts` and `src/lib/services/mapeo.ts` from the same checkout) and evaluates about 15 hand-written leads at a fixed `ahora`. Build each `Interesado` in the frontend's own shape: Spanish `canal`/`medio` labels that `CANAL_API`/`MEDIO_API` map to the backend codes, `programa` code, `etapa` label, `mensaje`, `promociones`, `creado`, `primerContacto`, `interacciones` with `tipo` (`'Nota interna'` for internal notes) and `fecha`. If Node is not available, stop and report instead of hand-computing the expected values; save inputs and outputs to `apps/ia/tests/fixtures/frontend_cases.json` (`{now, cases: [{lead: {stage, channel, program, preferred_contact, message, promo_opt_in, created_at, first_contacted_at, contact_times, internal_note_times}, expected: {probabilidad, nivel, provisional?, factores}}]}`). Cover: applied stage, lost, mature open lead, provisional lead (age 3 days), no contact yet, contact after day 14, internal notes ignored, more than 4 contacts, no program, unknown program code, whitespace-only message, first response under 1 h, each special factor text ("Primera respuesta en N h", "Respondido en menos de 1 h", "N conversación(es)…", "Aún sin conversaciones", "No dejó mensaje", "No aceptó novedades"). Record the script's location and Node version in `specs/002-ia-analytics/quickstart.md`. Also save `apps/ia/tests/fixtures/model_labels.json` with the 22 `{variable: etiqueta}` labels from `importancia`.
- [ ] T015 [P] Write `apps/ia/tests/test_features.py`: `vector(facts, now)` returns 22 floats in `FEATURES` order; `cut = min(created_at + 14 d, now)`; hours from `first_contacted_at` only when it is ≤ cut, else `cut − created_at`, never negative; `log1p(min(hours, 336))`; contacts counted in `[created_at, cut]`, capped at 4; no program or unknown program → `programa_orientacion`; unknown channel or contact method → zeros in that group; blank message → `dejo_mensaje = 0`; `js_round(x, n)` rounds half up (`js_round(0.125, 2) == 0.13`, `js_round(2.5, 0) == 3`) unlike Python's `round`. Observe failures.
- [ ] T016 Implement `apps/ia/features.py`: `FEATURES`, `LeadFacts` frozen dataclass (`public_id, stage, channel, program_code, preferred_contact, has_message, promo_opt_in, created_at, first_contacted_at, contact_times`; no personal data), `vector(facts, now)`, `js_round(x, digits)` (`math.floor(x * 10**d + 0.5) / 10**d`). Pure Python, no Django model or lead imports. T015 passes.

**Checkpoint**: Reached-stage rule, synthetic origin, model storage with atomic publish, and the feature vector are tested; stories can start in parallel.

## Phase 3: User Story 1 - Staff prioritize prospects by their probability of applying (Priority: P1) 🎯 MVP

**Goal**: `GET /api/v1/ia/predictions/` returns a prediction per current-cycle lead and the forecast, identical to `modelo.ts`.

**Independent Test**: Publish the fixture card (`frontend_model.json`), seed current-cycle leads, call the endpoint as staff: every lead keyed by `PG-…`; applied → `postuló`, lost → `cerrado`; open leads with probability, level, `provisional`, ≤ 4 factors; forecast consistent; 100 % of parity cases match.

### Tests for User Story 1 (write first, observe failures)

- [ ] T017 [P] [US1] Write `apps/ia/tests/test_parity.py`: for every case in `frontend_cases.json`, `predict(facts, card, now)` with `frontend_model.json` returns exactly the expected `nivel`, `factores` (texts, `efecto`, `peso`) and `provisional`, and `probabilidad` within 0.001 (SC-002, FR-007).
- [ ] T018 [P] [US1] Write `apps/ia/tests/test_predictions.py` for the rules in DM §3.1: stages enrolled/exam/interview/admitted → `{probabilidad: 1, nivel: "postuló", factores: []}` without `provisional`; lost → `{0, "cerrado", []}`; postuló checked before cerrado; open lead levels at the 0.40 / 0.20 boundaries (0.4 → alta, 0.399 → media, 0.2 → media, 0.199 → baja); provisional blend `w·p + (1 − w)·tasa_postulacion` with `w = max(days, 0)/14` and the level taken from the blended value; factors only with |contribution| ≥ 0.08, absent categories excluded, sorted by |contribution|, at most 4; a lead whose prospect is anonymized is still predicted.
- [ ] T019 [P] [US1] Write `apps/ia/tests/test_forecast.py` for DM §3.3: `interesados`, `postulantes_actuales` (current stage enrolled or later), `abiertos` (not applied, not lost or admitted), `postulantes_esperados_de_abiertos` = Σ rounded probabilities half-up to 1 decimal, `postulantes_proyectados` = round-half-up(actuales + Σ p), `conversion_proyectada` 1 decimal and 0 with no leads, `abiertos_por_nivel` counts; `abiertos == alta + media + baja`.
- [ ] T020 [P] [US1] Write `apps/ia/tests/test_prediction_facts.py`: `prediction_facts(cycle)` returns one `LeadFacts` per lead of that cycle only, with contact times limited to `CONTACT_NOTE_KINDS` notes in the first 14 days, `program_code` `None` for no program, `has_message` boolean; executes a constant number of queries (≤ 2) for 50 leads; the dataclass has no name, email, phone or message fields.
- [ ] T021 [P] [US1] Write `apps/ia/tests/test_predictions_api.py`: anonymous → 401 `not_authenticated`; signed-in non-staff → 403 `permission_denied`; `personal` and `director` → 200; no active model → 503 `model_unavailable` with the Spanish message; response keys exactly `pronostico`, `leads`; leads keyed by `public_id`, only current-cycle leads; no current cycle → zeros and `leads: {}`; adding a WhatsApp note through `leads.services.add_note` changes that lead's prediction on the next call (Story 1 scenario 5); no personal data appears in captured log records.
- [ ] T022 [P] [US1] Write `tests/contract/test_ia_analytics_schema.py` (pattern of `tests/contract/test_assistant_schema.py`, contract `specs/002-ia-analytics/contracts/openapi.yaml`) with the predictions part: operation `getPredictions` exists at `/api/v1/ia/predictions/` with bearer security; 200 body matches `Predictions` field by field (including `leads.additionalProperties` → `Prediction`, `nivel` enum with `postuló`); 401, 403, 503 responses use `ErrorEnvelope`; `model_unavailable` is in the generated error-code enum.

### Implementation for User Story 1

- [ ] T023 [US1] Implement `prediction_facts(cycle)` in `apps/ia/predictions.py`: one query over `Lead` for the cycle with `select_related("prospect", "program")` reduced by `.values(...)` to the DM §2.2 fields, and `ArrayAgg("notes__created_at", filter=Q(notes__kind__in=CONTACT_NOTE_KINDS, notes__created_at__lte=F("created_at") + timedelta(days=14)))` for contact times; build `LeadFacts`. T020 passes.
- [ ] T024 [US1] Implement `predict(facts, card, now)` in `apps/ia/predictions.py` following `modelo.ts` `predecir` line by line (R5): closed-stage shortcuts, contributions `coef·(v − media)/desviacion`, sigmoid, provisional blend with `card["datos"]["entrenamiento"]["tasa_postulacion"]`, factor selection and texts (labels from `card["importancia"]`), levels, `js_round` for probability (3), weight (2) and hours. T017 and T018 pass.
- [ ] T025 [US1] Implement `forecast(facts_list, predictions)` and `current_predictions(now)` in `apps/ia/predictions.py` (`current_predictions` raises `ModelUnavailable` when `active_model()` is `None`; returns `{"pronostico": …, "leads": {public_id: prediction}}` for the current cycle, or zeros and `{}` with no current cycle). T019 passes.
- [ ] T026 [US1] Add schema-only serializers `ForecastSerializer`, `FactorSerializer`, `PredictionSerializer` (with `provisional` not required) and `PredictionsSerializer` (`leads` as a `DictField(child=PredictionSerializer())`) to `apps/ia/api/serializers.py`; add `PredictionsView` (GET, default `IsStaffRole`, `extend_schema(operation_id="getPredictions", responses={200, 401, 403, 503})`) to a new `apps/ia/api/analytics_views.py` (never to `views.py`, which holds the chat view); route `ia/predictions/` in `apps/ia/api/urls.py`. Remove keys the contract omits (`provisional` on closed leads). T021 and T022 pass; `spectacular --validate --fail-on-warn` clean.
- [ ] T027 [US1] Add a `@pytest.mark.slow` budget test in `apps/ia/tests/test_predictions_performance.py`: 1,000 current-cycle leads with notes (bulk factories) predicted through the API in under 2 s (SC-004).

**Checkpoint**: Predictions work end to end with a fixture model; the portal's dashboard and prospect list can use them.

## Phase 4: User Story 2 - The Director reviews model quality, history and projection (Priority: P1)

**Goal**: `GET /api/v1/ia/model/` returns the active card; `GET /api/v1/reports/overview/` returns history and projection.

**Independent Test**: With the fixture card published and leads in two or more cycles, the model card matches the stored card; history has one row per cycle with leads, current one `vigente`, synthetic ones `sintetico`; projection follows R8; overview works with no model.

### Tests for User Story 2 (write first, observe failures)

- [ ] T028 [P] [US2] Write `apps/ia/tests/test_model_api.py`: 401 anonymous, 403 non-staff, 200 for both roles; 503 `model_unavailable` with no model; body equals the active `ModelVersion.card` exactly (after a second publish, the newer card).
- [ ] T029 [P] [US2] Write `apps/reporting/tests/test_history.py` for DM §3.4: one row per cycle with at least one lead, oldest first by `registration_opens`; `interesados` = leads; `postulantes` and `admitidos` from `with_reached` (an applied-then-lost lead counts; a corrected move does not); `conversion` = round-half-up(postulantes / interesados × 100, 1); `mediana_horas_primera_respuesta` = median hours of `first_contacted_at − created_at` (1 decimal), null when no lead has a first contact; `vigente` from `is_current`; `sintetico` true only when every lead has `created_via = synthetic`; a cycle without leads has no row.
- [ ] T030 [P] [US2] Write `apps/reporting/tests/test_projection.py` for R8 with a fixed `today`: `avance_calendario` = clamp((today − opens)/(closes − opens), 0, 1) × 100 at 1 decimal (before opening → 0, after closing → 100); `interesados_hoy`; `fraccion_historica_a_esta_fecha` = average over earlier cycles of the share of their leads created by the same calendar fraction (3 decimals); `interesados_esperados_al_cierre = round(interesados_hoy / fraction)`, null when no earlier cycle or fraction 0; `cierre_inscripciones` = close date; whole projection null when there is no current cycle.
- [ ] T031 [P] [US2] Write `apps/reporting/tests/test_overview_api.py`: 401 anonymous, 403 non-staff, 200 for both roles; keys exactly `historico`, `proyeccion`; works with no trained model; at most 4 queries.
- [ ] T032 [P] [US2] Extend `tests/contract/test_ia_analytics_schema.py` with `getModelCard` (`ModelCard`, `DataSet`, 401/403/503) and `getReportsOverview` (`Overview`, `CycleSummary` including `sintetico`, nullable `proyeccion` and `mediana_horas_primera_respuesta`, 401/403).

### Implementation for User Story 2

- [ ] T033 [US2] Add `ModelCardView` (GET, staff, returns `active_model().card` or raises `ModelUnavailable`) to `apps/ia/api/analytics_views.py` with schema-only `ModelCardSerializer` and nested serializers matching the contract in `apps/ia/api/serializers.py`; route `ia/model/`. T028 passes.
- [ ] T034 [US2] Implement `cycle_history()` in `apps/reporting/selectors.py` with database aggregation (`Count`, `with_reached`, `percentile_cont(0.5)` via a `Func`/`Aggregate` on the epoch hours, `BoolAnd` for `sintetico`). T029 passes.
- [ ] T035 [US2] Implement `current_projection(today)` in `apps/reporting/selectors.py` (lead creation dates of earlier cycles compared with each cycle's own calendar fraction). T030 passes.
- [ ] T036 [US2] Add `CycleSummarySerializer`, `ProjectionSerializer`, `OverviewSerializer` in `apps/reporting/api/serializers.py` and `OverviewView` (GET, staff, `extend_schema(operation_id="getReportsOverview")`, `today = timezone.localdate()` in America/Lima) in `apps/reporting/api/views.py`; route `reports/overview/` in `apps/reporting/api/urls.py`. T031 and T032 pass; schema validates with no warnings.
- [ ] T037 [US2] Add a `@pytest.mark.slow` test in `apps/reporting/tests/test_overview_performance.py`: four cycles × 1,000 leads, overview under 1 s (SC-004).

**Checkpoint**: The "IA y Analítica" page has its model card, history and projection.

## Phase 5: User Story 3 - The team trains and publishes a new model version (Priority: P2)

**Goal**: Synthetic past cycles in the database, and `train_model` that trains, evaluates and publishes only a model that beats the baseline.

**Independent Test**: `seed_demo_history` then `train_model`: new active version with test cycle 2026-II and synthetic origin; `--dry-run` publishes nothing; a run that fails the gate or lacks cycles leaves the active model unchanged.

### Tests for User Story 3 (write first, observe failures)

- [ ] T038 [P] [US3] Write `apps/leads/tests/test_historical_leads.py` for `insert_historical_leads(records)`: inserts prospects, leads, transitions and notes in one transaction with the given historical `created_at` and `first_contacted_at`; transitions must follow `TRANSITIONS` in order (an invalid sequence raises `ValidationError` and inserts nothing); LOST requires a `LossReason`; consent fields required; each lead's transition and note timestamps must be strictly increasing and not before the lead's `created_at` (equal or out-of-order timestamps raise `ValidationError`); `created_via` stored as given; rows that existed before the call keep their `created_at`; `public_id`s unique; no personal data logged.
- [ ] T039 [P] [US3] Write `apps/leads/tests/test_seed_demo_history.py`: refuses with `CommandError` when `DEMO_DATA_ALLOWED` is false; creates cycles 2025-II, 2026-I, 2026-II (not current, past registration dates); with a small `--per-cycle 200` run, each cycle has exactly `round(rate × 200)` applicants (via `with_reached`) for targets 24.1 / 26.2 / 26.8 %, admitted ≈ 60 % of applicants (±10 points), median first response 24–40 h, every lead `synthetic`, no open leads in past cycles, emails end with `@example.invalid`; command output and captured log records contain no prospect name, email or phone; second run skips every cycle; `--dry-run` writes nothing; same `--seed` → same counts.
- [ ] T040 [P] [US3] Write `apps/ia/tests/test_training.py` using a small synthetic dataset (factories or `insert_historical_leads`): eligible cycles exclude the current one and need leads; fewer than two → `TrainingError` with a Spanish message; fewer than 30 applicants or 30 non-applicants in a set → `TrainingError`; most recent closed cycle is the test set; features computed with `vector(facts, now=cut)`; target from `with_reached`; card passes `validate_card`; `umbral` is the F1-optimal training threshold at 2 decimals; baseline row `"Línea base (todos = tasa promedio)"` has `roc_auc` 0.5 and precision/recall/F1 0; `curva_roc` ≤ 25 points including (0,0) and (1,1); `importancia` has all 22 variables with labels from `model_labels.json`, sorted by |peso|; `datos.origen` says synthetic when any lead is synthetic, "datos reales de la Unidad de Posgrado" otherwise; same data and seed → same card apart from `version`/`entrenado`.
- [ ] T041 [P] [US3] Write `apps/ia/tests/test_train_model_command.py`: `--dry-run` prints the card summary and publishes nothing; a passing run publishes and activates a new version; a run whose LR ROC AUC < baseline + 0.05 (patch the fit to return a random model) exits non-zero, prints both values, and leaves the previous active version active; `TrainingError` → `CommandError` with the Spanish message; command output and captured log records contain no prospect name, email, phone or `PG-` identifier.

### Implementation for User Story 3

- [ ] T042 [US3] Implement `insert_historical_leads(records)` in `apps/leads/services.py` per R7 (validate every record with the domain rules first, then `bulk_create` prospects, leads with unique `public_id`s, transitions and notes; then set `created_at`/`first_contacted_at` only on the rows just inserted, inside the same `transaction.atomic()`). Define the record dataclasses in `apps/leads/domain.py` or `services.py`. T038 passes.
- [ ] T043 [US3] Implement `apps/leads/management/commands/seed_demo_history.py` per R7: gated by `DEMO_DATA_ALLOWED`; options `--seed` (default 2026), `--per-cycle` (default 1000), `--dry-run`; creates or reuses the three cycles through the ORM as `seed_demo_data` does; hidden score (hand-set effects plus noise) where exactly the top `round(rate × n)` leads become applicants; log-normal first response with median ≈ 32 h; ≈ 60 % of applicants admitted; non-applicants end in LOST with a reason; contact notes with kinds whatsapp/call/email plus some internal notes; fake prospects with `@example.invalid` emails; calls `insert_historical_leads`; skips cycles that already have leads. T039 passes.
- [ ] T044 [US3] Implement the training pipeline in `apps/ia/training.py` per R4: `TrainingError`; `build_dataset()` (eligible cycles, split, facts via `apps.ia.predictions.prediction_facts`, target via `with_reached`, `vector(facts, now=min(created_at + 14 d, now))`); `train(seed=0)` fitting `StandardScaler` + `LogisticRegression` and `RandomForestClassifier(random_state=seed)` (imports inside the function), metrics, threshold, baseline, downsampled ROC, importance and `parametros` (scaler `mean_`, `scale_` with 0 replaced by 1.0, coefficients, intercept), `version`/`entrenado` in UTC, metrics rounded to 3 decimals; returns the card and the gate result; validate the card with `apps.ia.model_card.validate_card`. T040 passes.
- [ ] T045 [US3] Implement `apps/ia/management/commands/train_model.py` (`--dry-run`, `--seed`): calls `training.train`, prints the summary (cycles, n, rates, ROC AUC of each model, threshold), enforces the gate (LR ROC AUC ≥ baseline + 0.05), publishes through `ia.services.publish_model`. T041 passes.
- [ ] T046 [US3] Add a `@pytest.mark.slow` test in `apps/ia/tests/test_training_performance.py`: `seed_demo_history` (3 × 1,000) plus `train_model` finishes under 2 minutes, publishes a model that passes the gate, and the overview shows the three past cycles as `sintetico` (SC-003, SC-005).

**Checkpoint**: The real flow works without fixtures: seed history, train, publish, predict.

## Phase 6: Polish & Cross-Cutting Concerns

- [ ] T047 [P] Add a "Documented exceptions" entry to `docs/architecture/api-guidelines.md` citing ADR-0013: the 006 chat (`respuesta`, `fuente`) and the three 002 IA and reports routes use the frontend's Spanish field names and values (G1); error codes stay English. Mark ADR-0013 `Accepted` (status line and `docs/adr/README.md`) only when the 002 pull request is approved.
- [ ] T048 [P] Update `specs/002-ia-analytics/frontend-alignment.md`: status, G16 confirmed, and the §6 pending items (frontend confirmation of §3 including `sintetico`, Director confirmation of the calibration figures).
- [ ] T049 [P] Update `docs/architecture/roadmap.md` 002 section and `docs/architecture/overview.md` §6 if any module name differs from the plan; add `seed_demo_history` and `train_model` to the commands list in `CLAUDE.md`.
- [ ] T050 Run quickstart Q1–Q5 on Docker Compose and record results (counts, rates, ROC AUC, timings) in `specs/002-ia-analytics/quickstart.md`.
- [ ] T051 Run all quality gates from `CLAUDE.md` (ruff check, ruff format --check, pytest with coverage ≥ 80 % for `apps/*`, `makemigrations --check`, `spectacular --validate --fail-on-warn`, `check --deploy`) and fix any failure.
- [ ] T052 Q6 end-to-end with the frontend (SC-001): point the portal at the backend, check dashboard, prospect list and "IA y Analítica" with no console errors; record the result. Needs the frontend team or a local frontend checkout.

## Dependencies & Execution Order

- **Phase 1** → **Phase 2** → stories. T004 depends on T003; T001 before T044.
- **Phase 2**: T007 after T006; T010 → T011 → T012 after T009; T016 after T015 and needs `FEATURES`; T014 before US1 tests.
- **US1** (Phase 3) needs T007, T012, T014, T016. **US2** needs T007, T008, T012; it uses the fixture card, so it does not wait for US3. **US3** needs T007, T008, T011, T012, T016 and T023 (`prediction_facts`).
- US1 and US2 can run in parallel after Phase 2. US3 can start its leads part (T038, T039, T042, T043) right after Phase 2; T044 waits for T023.
- **Polish** after the stories it documents; T052 can run whenever US1 and US2 are done.

```text
Setup ─► Foundational ─┬─► US1 (predictions) ──┐
                       ├─► US2 (card, reports) ┼─► Polish
                       └─► US3 (seed, train) ──┘   (T044 needs T023)
```

## Parallel Examples

- **Phase 2**: T006, T009, T015 (three test files) together; then T008, T013 alongside the implementations.
- **US1**: T017, T018, T019, T020, T021, T022 together (separate test files), then T023 → T024 → T025 → T026.
- **US2**: T028, T029, T030, T031, T032 together; T033 in parallel with T034/T035 (different apps).
- **US3**: T038, T039, T040, T041 together; T042 → T043 in `leads` while T044 → T045 proceed in `ia` once T023 exists.

## Implementation Strategy

1. **MVP = Phases 1–3**: predictions with the frontend's own model file published as a fixture. The dashboard and prospect list work against the API.
2. **Add US2**: model card, history and projection complete the "IA y Analítica" page.
3. **Add US3**: synthetic history and our own trained model replace the fixture; retrain later on real data from feature 004 with no code change.
4. Commit after each task or logical group (Conventional Commits); open the PR only when the user asks.
