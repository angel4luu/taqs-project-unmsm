# Data Model: IA and Analytics (002)

**Date**: 2026-12-06 · **Plan**: [plan.md](plan.md) · **Research**: [research.md](research.md)

002 adds one stored table (`ia.ModelVersion`), one choice value on an existing field
(`CreatedVia.SYNTHETIC`) and one read helper in `leads`. Everything else is computed on request.

## 1. Stored

### 1.1 `ia.ModelVersion` (new)

One trained, published model. Inserted by `ia.services.publish_model()`; only `is_active` ever
changes afterwards.

| Field | Type | Rules |
|---|---|---|
| `id` | BigAutoField | primary key |
| `version` | CharField(13) | unique; `YYYYMMDD-HHMM` in UTC at training time, e.g. `20261206-1530` |
| `trained_at` | DateTimeField | UTC; equals `card["entrenado"]` |
| `card` | JSONField | the whole `GET /ia/model/` document (§3.2); validated before insert |
| `is_active` | BooleanField | default `False`; partial unique constraint `one_active_model` on `is_active=True` |
| `created_at` | DateTimeField | `auto_now_add` |

- Meta: `ordering = ["-trained_at"]`; verbose names in Spanish ("versión del modelo").
- **Card validation** (`ia.model_card.validate_card`, lead-free, test-first): all top-level keys present;
  `parametros.variables` equals the 22 names in contract order; `media`, `desviacion` and
  `coeficientes` have 22 numbers each; every `desviacion` > 0 (a constant feature gets 1.0 so
  its contribution is 0); `ventana_dias == 14`; `0 ≤ umbral ≤ 1`; metrics within [0, 1];
  `importancia` lists all 22 variables with a label. A card that fails is never published.
- **Publish** (`publish_model(card) -> ModelVersion`): one transaction; lock the active row with
  `select_for_update`, set it inactive, insert the new row active. The constraint makes a second
  concurrent publisher fail instead of leaving two active rows.
- **No personal data**: the card holds only aggregates and parameters (FR-018).
- Admin: read-only list for superusers (version, trained_at, active, ROC AUC); no add, change or
  delete. Permissions: the Director group gets `view_modelversion` (migration RunPython, as in
  catalog 0003 and ia 0001).
- Migration `ia/0003_modelversion.py`, reversible.

### 1.2 `leads.CreatedVia` (changed)

| Value | Label | Use |
|---|---|---|
| `synthetic` (new) | "Datos sintéticos (demo)" | leads made by `seed_demo_history`; the same value is added to `ConsentSource` for their prospects |

Choices-only migration `leads/0002_synthetic_origin.py`, reversible. Not exposed in any
API response (001 does not serialize `created_via`).

### 1.3 Existing data read (feature 001, unchanged)

| Entity | Fields used | Why |
|---|---|---|
| `Lead` | `public_id`, `stage`, `channel`, `program.code` (nullable), `preferred_contact`, `message` (empty or not, never the text), `cycle`, `created_via`, `created_at`, `first_contacted_at` | features, targets, history |
| `Prospect` | `promo_opt_in` only | `acepta_promociones` |
| `StageTransition` | `to_stage`, `is_correction`, `created_at` | applied/admitted (§2.1) |
| `FollowUpNote` | `kind`, `created_at` | contacts in 14 days |
| `AdmissionCycle` | `code`, `registration_opens`, `registration_closes`, `is_current` | splits, history, projection |

## 2. Domain rules (read helpers)

### 2.1 Reached stage (`leads.selectors`, new)

`with_reached(queryset)` annotates `applied` and `admitted` booleans.

- A lead **reached** stage S when it has a transition with `is_correction = False` into S or a
  later funnel stage (`enrolled < exam < interview < admitted`), and the next transition of
  that lead (by `created_at`) is not a correction.
- **applied** = reached `enrolled`; **admitted** = reached `admitted`.
- Test-first cases: straight path; applied then lost (applied = true); move to enrolled undone
  by a correction (applied = false); enrolled → exam, exam undone (applied = true); a lead with
  only its creation transition.

### 2.2 Lead facts (`ia.predictions.prediction_facts`)

A frozen dataclass per lead, loaded in one query; contains no personal data:

`public_id, stage, channel, program_code | None, preferred_contact, has_message: bool,
promo_opt_in: bool, created_at, first_contacted_at | None, contact_times: list[datetime]`
(`contact_times` = notes with kind in `CONTACT_NOTE_KINDS`, within the first 14 days).

### 2.3 Feature vector (`ia.features.vector(facts, now) -> list[float]`)

Order and formulas in [research.md R5](research.md#r5-feature-computation-and-parity-with-modelots):

| # | Name | Value |
|---|---|---|
| 1–7 | `canal_facebook` … `canal_referral` | one-hot of `channel` |
| 8–15 | `programa_mgti`, `_msw`, `_mia`, `_madi`, `_mcs`, `_dis`, `_ddt`, `_orientacion` | one-hot; none/unknown → `orientacion` |
| 16–18 | `medio_whatsapp`, `medio_email`, `medio_phone` | one-hot of `preferred_contact` |
| 19 | `dejo_mensaje` | 1 if message non-blank |
| 20 | `acepta_promociones` | 1 if `promo_opt_in` |
| 21 | `log_horas_primera_respuesta` | `log1p(min(hours, 336))` |
| 22 | `contactos_14d` | contacts in `[created_at, cut]`, max 4 |

## 3. Computed (API objects)

Shapes are fixed by [contracts/openapi.yaml](contracts/openapi.yaml) and frontend-alignment §3.

### 3.1 `Prediccion` (per lead of the current cycle)

| Case (current stage) | `probabilidad` | `nivel` | `provisional` | `factores` |
|---|---|---|---|---|
| `enrolled`, `exam`, `interview`, `admitted` | 1 | `postuló` | absent | `[]` |
| `lost` | 0 | `cerrado` | absent | `[]` |
| open, age ≥ 14 days | model, 3 dec | `alta` ≥ 0.40 · `media` ≥ 0.20 · `baja` | `false` | ≤ 4 |
| open, age < 14 days | blended with `tasa_postulacion` of training, 3 dec | same thresholds on the blended value | `true` | ≤ 4 |

`Factor = {factor: str, efecto: "sube"|"baja", peso: float(2 dec)}`: features with
|contribution| ≥ 0.08, absent categories excluded, sorted by |contribution|, top 4; Spanish
texts per research R5. Postuló is checked before cerrado.

### 3.2 Model card (`ModelVersion.card`)

`version, entrenado (ISO-8601 UTC), algoritmo ("Regresión logística (scikit-learn)"), objetivo
("Probabilidad de que el interesado postule (llegue a Inscrito)"), ventana_dias (14),
datos {entrenamiento {procesos, n, tasa_postulacion}, prueba {…}, origen}, umbral, metricas
{accuracy, precision, recall, f1, roc_auc, matriz_confusion {vn, fp, fn, vp}}, comparacion [3
rows: "Regresión logística" (elegido), "Random Forest", "Línea base (todos = tasa promedio)"],
curva_roc [≤ 25 {fpr, tpr}], importancia [22 {variable, etiqueta, peso}], parametros {variables,
media, desviacion, coeficientes, intercepto}`. Metrics rounded to 3 decimals.

Consistency rules (tested): `vn + fp + fn + vp == datos.prueba.n`; accuracy, precision, recall
and F1 recomputed from the matrix equal the reported values (± 0.001); `comparacion` has exactly
one `elegido`.

### 3.3 `Pronostico` (cycle forecast)

Over the current cycle's leads, with `p` = each open lead's rounded probability:

| Field | Rule |
|---|---|
| `interesados` | number of leads |
| `postulantes_actuales` | leads whose current stage is enrolled or later |
| `abiertos` | leads neither applied nor closed (`lost`/`admitted`) |
| `postulantes_esperados_de_abiertos` | Σ p, rounded half-up to 1 decimal |
| `postulantes_proyectados` | round-half-up(`postulantes_actuales` + Σ p) |
| `conversion_proyectada` | (`postulantes_actuales` + Σ p) / `interesados` × 100, 1 decimal; 0 when no leads |
| `abiertos_por_nivel` | counts of open leads per `alta`/`media`/`baja` |

No current cycle → all zeros and `leads: {}` (still 200 when a model exists).

### 3.4 History row (`reporting.selectors.cycle_history`)

`proceso` (cycle code), `vigente` (`is_current`), `interesados`, `postulantes` (applied, §2.1),
`admitidos` (admitted, §2.1), `conversion` (%, 1 dec; 0 when no leads), 
`mediana_horas_primera_respuesta` (1 dec or null), `sintetico` (all leads synthetic; additive
field, G16). One row per cycle with at least one lead, oldest first.

### 3.5 Projection (`reporting.selectors.current_projection`)

`proceso`, `avance_calendario` (%, 1 dec, clamped 0–100), `interesados_hoy`,
`fraccion_historica_a_esta_fecha` (0–1, 3 dec; 0 when no earlier cycle),
`interesados_esperados_al_cierre` (int or null), `cierre_inscripciones` (date). Null object
when there is no current cycle. Formulas in [research.md R8](research.md#r8-history-and-projection-reporting-app).

## 4. State

`ModelVersion.is_active`: `inactive → active` only through `publish_model`; the previously
active row goes `active → inactive` in the same transaction. Rows are never deleted.
