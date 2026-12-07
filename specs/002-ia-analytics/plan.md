# Implementation Plan: IA and Analytics

**Branch**: `002-ia-analytics` | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-ia-analytics/spec.md`, plus
[frontend-alignment.md](frontend-alignment.md) (gaps G1–G15, contract §3).

**Base**: `main` at `88d0dc9` (001 and 006 merged; `apps/ia` exists). The public chat is out of
scope (006).

## Summary

Three staff endpoints that the frontend's portal already calls: `GET /api/v1/ia/predictions/`,
`GET /api/v1/ia/model/` and `GET /api/v1/reports/overview/`, in the frontend's Spanish-named
shapes. Predictions are computed on request in plain Python from the active model's stored
parameters, line for line with the frontend's `modelo.ts`, and a parity test against outputs of
`modelo.ts` proves they match (SC-002). A management command `train_model` trains a logistic
regression (scikit-learn), compares it with a random forest and a baseline on the most recent
closed cycle, and publishes a new `ModelVersion` atomically only if it beats the baseline by
0.05 ROC AUC. A demo-only command `seed_demo_history` creates the three synthetic past cycles
through a new `leads` service for historical leads, which feature 004 will reuse. A new
`reporting` app serves per-cycle history and the current cycle's projection.

## Technical Context

**Language/Version**: Python 3.12, Django 5.2 LTS

**Primary Dependencies**: Django REST Framework, drf-spectacular, simplejwt (existing);
**new**: `scikit-learn` (brings numpy, scipy, joblib, threadpoolctl), training only ([R3](research.md#r3-new-dependency-scikit-learn))

**Storage**: PostgreSQL 16. New table `ia_modelversion` (card as JSONField); new choice
`CreatedVia.SYNTHETIC`; synthetic history stored as ordinary leads ([data-model.md](data-model.md))

**Testing**: pytest + pytest-django + factory_boy on PostgreSQL; contract tests against the
generated schema (as `tests/contract/test_assistant_schema.py`); parity fixtures from `modelo.ts`;
`@pytest.mark.slow` budget tests

**Target Platform**: Linux container (Docker Compose locally, Render staging with demo data only)

**Project Type**: Web service (modular Django monolith, REST API for a separate Next.js frontend)

**Performance Goals**: predictions for about 1,000 leads < 2 s, overview < 1 s (SC-004); training
on 3 × 1,000 leads < 2 min (SC-005)

**Constraints**: exact parity with `modelo.ts` (probability ± 0.001, same level and factors);
Spanish field names as the frontend expects (G1); no personal data in features, logs, errors or
the model card; one active model, atomic switch; no Celery or Redis; web requests never import
scikit-learn

**Scale/Scope**: about 1,000 leads per cycle, 3–4 cycles; a few training runs per semester; 2
staff roles

No NEEDS CLARIFICATION items remain; the open design points are settled in
[research.md](research.md) R1–R11.

## Constitution Check

*GATE: checked before research and after Phase 1 design. Constitution v1.2.0.*

| Rule | Design response | Status |
|---|---|---|
| I. API-first, OpenAPI is the contract, frontend client is the reference | Three `/api/v1/` routes in the frontend's shapes (`contracts/openapi.yaml`); generated schema checked by contract tests; Spanish names follow ADR-0013 (proposed with this feature) and are listed as exceptions in `api-guidelines.md` (G1). | Pass |
| I. Shared services; admin limited | Training, publishing and synthetic seeding are services called by commands; admin only shows a read-only model version list to superusers and Director view permission. No Kanban or report pages in the admin. | Pass |
| I. Spanish error envelope | New `model_unavailable` (503) in the 001 envelope; added to `ERROR_CODES` and the 001 contract enum. | Pass |
| II. Traceability, append-only history | 002 only reads leads for predictions and reports. The synthetic seed inserts history through a `leads` service that validates transitions and loss reasons, and only sets timestamps on rows it inserts in the same transaction ([R7](research.md#r7-synthetic-past-cycles-g8-fr-013)). Corrections excluded from "reached" ([R6](research.md#r6-applied-and-reached-a-stage-with-corrections)). | Pass |
| III. Test-first for indicators and domain rules; contract tests; PostgreSQL; ≥ 80 % | Tests first for reached-stage, history, projection, features, factors, provisional blend, forecast, card validation, publish gate and atomic switch; contract tests for 200/401/403/503 on each route. | Pass |
| IV. Least privilege, no personal data | Staff-only routes (default `IsStaffRole`, both roles, G13); features and card hold no names, emails, phones or text; synthetic prospects use `@example.invalid`. The 006 assistant isolation test is narrowed but still enforced ([R10](research.md#r10-fixing-the-006-isolation-test)). | Pass |
| IV. Public endpoints | None added. | Pass |
| V. MVP simplicity; every new dependency justified | One dependency, scikit-learn, justified in R3 and the table below. No new datastore or broker; model stored in PostgreSQL. | Pass (justified) |
| Stack: idempotent data loads with dry run | `seed_demo_history` skips cycles that have leads and has `--dry-run`; `train_model --dry-run` publishes nothing. | Pass |
| Environments: demo data only on staging | Synthetic seed gated by `DEMO_DATA_ALLOWED`; model card and history flag synthetic data. | Pass |
| Architecture baseline | `ia` (predictions, training) and `reporting` (history, projection) follow overview §6 dependency rules: `ia → leads, catalog, core`; `reporting → leads, catalog, core`. The reached-stage rule lives in `leads`. | Pass |
| Quality gates | ruff, format, pytest + coverage, migrations check, `spectacular --validate --fail-on-warn`, `check --deploy`. | Pass |

**Post-design re-check (after Phase 1)**: Pass. The design adds no public endpoint, no broker
and no datastore. The one new dependency is justified. The only change to 006 code is narrowing
an import-scan test, and the runtime query-capture guarantee stays. The Spanish field names deviate from
the `api-guidelines.md` naming rule, so ADR-0013 records the decision (for 002 and the already
merged 006 chat) and is accepted with this feature's PR; `api-guidelines.md` lists the exceptions.
No Accepted ADR is contradicted.

## Project Structure

### Documentation (this feature)

```text
specs/002-ia-analytics/
├── spec.md
├── frontend-alignment.md     # G1–G15 (+ G16 added by this plan: additive `sintetico`)
├── plan.md                   # this file
├── research.md               # R1–R11
├── data-model.md
├── quickstart.md
├── contracts/openapi.yaml
├── checklists/requirements.md
└── tasks.md                  # /speckit-tasks
```

### Source Code (repository root)

```text
apps/
  leads/
    domain.py                       # + CreatedVia.SYNTHETIC
    selectors.py                    # + with_reached() (applied / admitted, corrections excluded)
    services.py                     # + insert_historical_leads(records)
    migrations/0002_createdvia_synthetic.py
    management/commands/seed_demo_history.py   # demo-only, idempotent, --dry-run, --seed
    tests/test_reached.py, test_historical_leads.py, test_seed_demo_history.py
  ia/
    models.py                       # + ModelVersion
    features.py                     # 22-feature vector, factor texts, JS-style rounding (pure)
    model_card.py                   # FEATURES-based card validation (pure, no lead imports)
    predictions.py                  # prediction_facts(), predict(), forecast()  (reads leads)
    training.py                     # dataset, fit LR / RF / baseline, metrics, card, validate_card
    selectors.py                    # + active_model()   (no lead imports)
    services.py                     # + publish_model()  (no lead imports)
    admin.py                        # + read-only ModelVersion admin
    api/serializers.py, urls.py                # + predictions/, model/ routes
    api/analytics_views.py                     # PredictionsView, ModelCardView (chat stays in views.py)
    management/commands/train_model.py         # --dry-run
    migrations/0003_modelversion.py            # + Director view_modelversion
    tests/
      fixtures/frontend_model.json, frontend_cases.json, model_labels.json
      test_features.py, test_predictions.py, test_parity.py, test_forecast.py,
      test_training.py, test_publish.py, test_predictions_api.py, test_model_api.py,
      test_privacy.py                          # narrowed scan (R10)
  reporting/                        # new app (label `reporting`)
    apps.py, selectors.py
    api/serializers.py, views.py, urls.py      # overview/
    tests/test_history.py, test_projection.py, test_overview_api.py
  core/
    exceptions.py                   # + ModelUnavailable (503, model_unavailable)
    api/serializers.py              # + "model_unavailable" in ERROR_CODES
config/
  settings/base.py                  # + apps.reporting
  urls.py                           # + reporting routes
tests/contract/
  test_ia_analytics_schema.py       # generated schema vs specs/002 contract
pyproject.toml, uv.lock             # + scikit-learn
docs/architecture/api-guidelines.md # + documented exceptions (G1, ADR-0013)
docs/adr/0013-spanish-field-names-for-frontend-owned-shapes.md
specs/001-frontend-integration-api/contracts/openapi.yaml  # + model_unavailable in enum
```

**Structure Decision**: The existing modular monolith. Predictions and training go in `apps/ia`
and per-cycle reports in a new `apps/reporting`, as overview §6 and the roadmap assign them. All
lead access in `ia` is confined to `predictions.py`, `training.py` and the `train_model`
command, so the 006 assistant modules stay free of lead imports. Historical lead creation is a
`leads` service, because only `leads` writes leads.

## Phase outline for `/speckit-tasks`

1. **Setup**: scikit-learn dependency; `reporting` app skeleton; `model_unavailable` error code;
   narrow the 006 import-scan test.
2. **Foundational**: `leads.with_reached()` (test-first); `CreatedVia.SYNTHETIC`;
   `ModelVersion` + `publish_model` + `active_model`; `features.py` with the parity fixtures.
3. **US1 (P1) Predictions**: facts query, scoring, factors, forecast, endpoint, contract tests,
   performance test.
4. **US2 (P1) Model card, history, projection**: model endpoint, `reporting` selectors and
   endpoint, contract tests. Uses a fixture card until US3 lands, so US1 and US2 do not wait
   for training.
5. **US3 (P2) Training and synthetic history**: `insert_historical_leads`,
   `seed_demo_history`, `training.py`, `train_model`, publish gate, budget test.
6. **Polish**: api-guidelines exception, frontend-alignment G16 and status, quickstart run
   (Q1–Q6), full gates.

## Complexity Tracking

| Item | Why needed | Simpler alternative rejected because |
|---|---|---|
| New dependency `scikit-learn` (constitution V) | The spec requires an alternative model (random forest) and standard metrics and ROC (FR-010, G9); the frontend's card names scikit-learn | Hand-written logistic regression with numpy cannot provide the random forest comparison without much more custom code; a separate training image doubles the builds for a rarely run command |
| Setting `created_at` on just-inserted historical rows | Synthetic (and later imported) history must carry its real dates; `created_at` is `auto_now_add` | Calling `register_lead`/`change_stage` stamps today's date on every row; editing timestamps afterwards would change stored append-only history |
