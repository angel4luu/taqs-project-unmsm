# Frontend Alignment Register: IA and Analytics (002)

**Date**: 2026-11-30 · **Frontend reviewed**: `SebastianAyala201/posgrado-fisi-crm` @ `577713f`
(same commit as feature 001)

**Status**: Implemented on branch `002-ia-analytics` (2026-12-07). Decisions taken 2026-11-30;
contract §3 (with G16) still to be confirmed with the frontend team. The public chat assistant
(G12) moved to feature `006-admission-assistant`.

## 1. Sources reviewed

| File | What it tells us |
|---|---|
| `src/lib/services/repositorio.ts` | `RepositorioHttp`: `GET /ia/predictions/`, `GET /ia/model/`, `GET /reports/overview/`, `POST /ia/chat/ {messages}`. `RepositorioLocal`: how demo mode builds the same objects. |
| `src/lib/domain/tipos.ts` | `Prediccion`, `Factor`, `Pronostico`, `ResumenProceso`, `Analitica`, `MensajeChat` |
| `src/lib/ia/modelo.ts` | Feature vector, standardization, contributions, provisional blending, factor labels, level thresholds, forecast. States it mirrors backend `apps/ia/features.py` and `prediccion.py`. |
| `src/lib/ia/modelo.json` | The `Modelo` shape (`typeof MODELO`): model card plus parameters. Data origin already says "sintético calibrado con las cifras de la Unidad de Posgrado". |
| `src/lib/ia/historico-demo.json` | Three past cycles (2025-II, 2026-I, 2026-II), 1,000 prospects each, conversion 24–27 % |
| `src/lib/ia/asistente.ts`, `src/components/Asistente.tsx` | Chat widget on the **public landing page**; local FAQ in demo mode; backend "uses an LLM if a key is configured" |
| `src/lib/store.tsx` | Loads predictions on portal start; on error sets them to `null` and the portal hides IA figures |
| `src/app/portal/(app)/analitica/page.tsx` | "IA y Analítica" page: forecast KPIs, projection, history chart, model metrics, confusion matrix, importance, "contactar primero" |
| `src/app/portal/(app)/page.tsx`, `interesados/page.tsx` | Dashboard forecast banner; probability column in the list |
| `src/lib/services/ia.ts`, `src/app/portal/(app)/ia/page.tsx` | Older rule-based demo, page not linked from navigation |

## 2. Gaps and decisions

| Id | Gap | Decision |
|---|---|---|
| G1 | The IA responses use **Spanish field names** (`pronostico`, `probabilidad`, `factores`…) and Spanish level values (`postuló`, `cerrado`), unlike 001's English snake_case. The frontend has no mapping layer for them. | **Backend adopts the Spanish names as is** (constitution I: the frontend client is the reference contract). Recorded as a documented exception in `api-guidelines.md` during the plan. |
| G2 | A comment in `ia.ts` mentions `POST /ia/predict/`; the client code calls `GET /ia/predictions/`. | Follow the code: **`GET /api/v1/ia/predictions/`**. `ia.ts` is legacy (G14). |
| G3 | `GET /ia/model/` must return the full `modelo.json` shape, including `parametros` (means, deviations, coefficients, intercept). | Return the active model version in exactly that shape. Parameters are not sensitive (no personal data). |
| G4 | Predictions are one object `{pronostico, leads: {[id]: Prediccion}}` for the whole current cycle. | Same shape, keyed by lead `public_id` (`PG-XXXXXX`), current cycle only. |
| G5 | Target: "Probabilidad de que el interesado postule (llegue a Inscrito)". | Applicant = reached `enrolled` or later in the stage history, corrections excluded. |
| G6 | `modelo.ts` replicates the backend features; demo and API must agree. | The backend uses the **same 22 features, order and formulas**. A parity test runs the frontend's `modelo.ts` logic (ported fixtures) against the backend on the same model file. |
| G7 | Level thresholds and factors: `alta` ≥ 0.40, `media` ≥ 0.20; provisional blending under 14 days; up to 4 factors with \|contribution\| ≥ 0.08; specific Spanish factor texts. `ia.ts` uses 0.15 for media. | Follow **`modelo.ts`** (0.40 / 0.20). `ia.ts` is legacy. Factor texts copied verbatim. |
| G8 | No real 2025 data until feature 004. The frontend's model is already trained on synthetic data and says so. | **Decided (Q3 = A)**: a demo-only seed creates the past cycles 2025-II, 2026-I and 2026-II as synthetic leads in the database (≈1,000 each, calibrated on `historico-demo.json`). Training, history and projection read the database; 004 replaces them with real data, then retrain. The model card states the origin. |
| G9 | The model file shows logistic regression chosen over random forest even though RF scores slightly higher, and a baseline. | Keep logistic regression as the published model (explainable factors need a linear model); RF and baseline are reported for comparison. Publish only if it beats the baseline. |
| G10 | History rows: `proceso, vigente, interesados, postulantes, admitidos, conversion, mediana_horas_primera_respuesta`. Demo mode reads them from a JSON file. | Computed from the leads of each admission cycle in the database. |
| G11 | `proyeccion` needs, for earlier cycles, how many prospects they had registered at the same point of their calendar. | Computed from earlier cycles' `registration_opens/closes` and lead creation dates. Empty `interesados_esperados_al_cierre` when there is no earlier cycle. |
| G12 | The chat is a **public, anonymous** widget on the landing page. The constitution (IV) limits public endpoints to registration; `api-guidelines.md` already lists `POST /ia/chat/` as public. Visitors may type personal data, and an external LLM means a transfer abroad (Ley 29733). | **Moved to feature 006** (decided: Q1 = A amend the constitution for one public assistant endpoint; Q2 = B language model with FAQ fallback, behind an ADR). |
| G13 | The frontend shows IA figures to both roles. | Both staff roles (001 FR-013 matrix). Anonymous → 401. |
| G14 | `/portal/ia/` page and `services/ia.ts` use a different, rule-based "probability". The page is not in the navigation. | Out of scope. Suggest the frontend team delete it (optional, not required). |
| G15 | When predictions fail, `store.tsx` sets them to `null` and the portal hides IA figures. | No model → `503` with `model_unavailable` code and Spanish message; portal degrades gracefully. |
| G16 | Story 2 scenario 4 asks the history to say when data is synthetic, but the history row has no field for it. | **Added by the plan (2026-12-06)**: an extra boolean `sintetico` on each history row. Additive; the frontend ignores unknown fields and may show it later. |

## 3. Contract (from the frontend types)

```text
GET /api/v1/ia/predictions/     (staff)
200 {
  "pronostico": {
    "interesados": int, "postulantes_actuales": int, "abiertos": int,
    "postulantes_esperados_de_abiertos": float(1 dec), "postulantes_proyectados": int,
    "conversion_proyectada": float(1 dec, %),
    "abiertos_por_nivel": {"alta": int, "media": int, "baja": int}
  },
  "leads": {
    "PG-7K3M9Q": {
      "probabilidad": float(3 dec), "nivel": "alta"|"media"|"baja"|"postuló"|"cerrado",
      "provisional": bool (open leads only),
      "factores": [{"factor": str, "efecto": "sube"|"baja", "peso": float(2 dec)}]   # ≤ 4
    }
  }
}

GET /api/v1/ia/model/           (staff)
200 { "version", "entrenado", "algoritmo", "objetivo", "ventana_dias",
      "datos": {"entrenamiento": {"procesos": [str], "n": int, "tasa_postulacion": float},
                "prueba": {...same...}, "origen": str},
      "umbral": float,
      "metricas": {"accuracy","precision","recall","f1","roc_auc",
                   "matriz_confusion": {"vn","fp","fn","vp"}},
      "comparacion": [{"modelo", "elegido", "accuracy","precision","recall","f1","roc_auc"}],
      "curva_roc": [{"fpr","tpr"}],
      "importancia": [{"variable","etiqueta","peso"}],
      "parametros": {"variables": [str x22], "media": [..], "desviacion": [..],
                     "coeficientes": [..], "intercepto": float} }

GET /api/v1/reports/overview/   (staff)
200 { "historico": [{"proceso","vigente","interesados","postulantes","admitidos",
                     "conversion","mediana_horas_primera_respuesta"|null,
                     "sintetico"}],   # sintetico: additive (G16)
      "proyeccion": {"proceso","avance_calendario","interesados_hoy",
                     "fraccion_historica_a_esta_fecha",
                     "interesados_esperados_al_cierre"|null,"cierre_inscripciones"} | null }

```

Errors use the 001 envelope `{error: {code, message, details?, request_id}}`; the frontend shows
`error.message`.

The 22 feature names (order matters): `canal_facebook, canal_instagram, canal_linkedin,
canal_tiktok, canal_whatsapp, canal_web, canal_referral, programa_mgti, programa_msw,
programa_mia, programa_madi, programa_mcs, programa_dis, programa_ddt, programa_orientacion,
medio_whatsapp, medio_email, medio_phone, dejo_mensaje, acepta_promociones,
log_horas_primera_respuesta, contactos_14d`.

## 4. What the backend absorbs

- Spanish field names and level values (G1).
- Exact replication of `modelo.ts` math and factor texts (G6, G7).
- Graceful "no model" error the portal already handles (G15).

## 5. Frontend change list

| Change | Required? |
|---|---|
| None for predictions, model card, overview | — |
| Delete the unused `/portal/ia/` page and `services/ia.ts` (G14) | Optional |
| Show the new `sintetico` flag on history rows (G16) | Optional |

## 6. Decisions and pending items

- [x] **Q3 Training data**: synthetic past cycles stored as demo leads (G8).
- [x] **Role access**: both staff roles (G13).
- [x] **Assistant (Q1, Q2)**: moved to `006-admission-assistant`.
- [x] **Spanish field names**: recorded in ADR-0013 (proposed, accepted with the 002 pull
  request) and in `api-guidelines.md` §2 as documented exceptions.
- [x] **Parity**: the backend matches `modelo.ts` on 18 cases generated by the frontend's own
  `predecir()` (`apps/ia/tests/fixtures/frontend_cases.json`).
- [ ] **Frontend confirmation**: send §3 (including the additive `sintetico`, G16) and §5 to the
  frontend team.
- [ ] **Calibration figures**: confirm with the Director that 24–27 % application rate and ~32 h
  median first response are reasonable for the synthetic cycles.
