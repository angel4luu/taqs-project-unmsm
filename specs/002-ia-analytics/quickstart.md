# Quickstart: IA and Analytics (002)

**Date**: 2026-12-06 · **Plan**: [plan.md](plan.md) · **Contract**: [contracts/openapi.yaml](contracts/openapi.yaml)

Validation guide for the three staff endpoints, the synthetic history and the training run.
Shapes are in the contract; rules in [data-model.md](data-model.md).

## Prerequisites

```bash
cp .env.example .env            # DEMO_DATA_ALLOWED=true locally
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_demo_data        # demo users + current cycle 2027-I
```

Sign in as a demo staff user and keep the token (001 quickstart, S2):

```bash
TOKEN=$(curl -s localhost:8000/api/v1/auth/token/ -H 'Content-Type: application/json' \
  -d '{"username":"<demo personal email>","password":"<demo password>"}' | jq -r .access)
AUTH="Authorization: Bearer $TOKEN"
```

## Q1. No model yet (G15, Edge Cases)

```bash
curl -s -H "$AUTH" localhost:8000/api/v1/ia/predictions/ | jq   # 503 model_unavailable
curl -s -H "$AUTH" localhost:8000/api/v1/ia/model/ | jq         # 503 model_unavailable
curl -s -H "$AUTH" localhost:8000/api/v1/reports/overview/ | jq # 200, history of 2027-I only
```

Expected: both IA calls return `{"error": {"code": "model_unavailable", "message": "El modelo de
predicción aún no está disponible.", ...}}`; the overview works, and `proyeccion` has
`interesados_esperados_al_cierre: null` (no earlier cycle).

## Q2. Synthetic history (FR-013)

```bash
docker compose exec web python manage.py seed_demo_history --dry-run
docker compose exec web python manage.py seed_demo_history
docker compose exec web python manage.py seed_demo_history       # second run: every cycle skipped
```

Expected: about 1,000 leads in each of 2025-II, 2026-I and 2026-II. The overview now shows four
rows; the three past ones have `sintetico: true`, conversion within one point of 24.1 / 26.2 /
26.8 %, and median first response near 32 h. With `DEMO_DATA_ALLOWED=false` the command refuses
to run.

## Q3. Training (Story 3)

```bash
docker compose exec web python manage.py train_model --dry-run   # prints the card, publishes nothing
docker compose exec web python manage.py train_model             # publishes and activates
```

Expected:

- Training cycles `2025-II, 2026-I`, test cycle `2026-II`; `datos.origen` says synthetic.
- Logistic regression ROC AUC ≥ baseline + 0.05; three rows in `comparacion`, one `elegido`.
- `GET /ia/model/` returns the new `version`. Running again publishes a second version; only the
  newest is active, the older is kept (admin list for a superuser at `/gestion/`).
- Under 2 minutes for about 3,000 leads (SC-005).
- Failure path: with only one closed cycle the command stops with a Spanish message and exit code
  1, and the active model (if any) stays the same.

## Q4. Predictions (Story 1)

```bash
curl -s -H "$AUTH" localhost:8000/api/v1/ia/predictions/ | jq '.pronostico, (.leads | to_entries[:3])'
```

Check:

- every 2027-I lead appears, keyed by `PG-…`; past-cycle leads do not
- applied leads `{"probabilidad": 1, "nivel": "postuló", "factores": []}`, lost leads `cerrado`
- open leads have `provisional`, a level matching the 0.40 / 0.20 thresholds, at most 4 factors
- `pronostico.abiertos == alta + media + baja`; `postulantes_proyectados ≈ postulantes_actuales +
  postulantes_esperados_de_abiertos`
- add a WhatsApp note to an open lead (001 S4), request again: its `contactos` factor or
  probability changes (Story 1 scenario 5)
- response under 2 s (SC-004)

## Q5. Access (SC-006, FR-016)

```bash
for p in ia/predictions ia/model reports/overview; do
  curl -s -o /dev/null -w "$p %{http_code}\n" localhost:8000/api/v1/$p/; done        # 401 each
```

A signed-in user who is in neither staff group gets 403; the Director and Personal UPG demo users
both get 200.

## Q6. Frontend end-to-end (SC-001)

Point the frontend at the backend (001 quickstart, frontend section), sign in, and open the
dashboard, the prospect list and "IA y Analítica". Expected: forecast banner, probability column,
model card, confusion matrix, history chart and projection all render from API data, with no
console errors and no frontend changes.

## Automated checks

```bash
docker compose exec web uv run pytest apps/ia apps/reporting apps/leads tests/contract
docker compose exec web uv run pytest -m slow apps/ia apps/reporting     # SC-004, SC-005 budgets
docker compose exec web uv run python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yaml
```

Plus the full quality gates in `CLAUDE.md`. The parity test (`apps/ia/tests/test_parity.py`)
must pass with 100 % of the frontend cases (SC-002).

## Parity fixtures (T014, recorded 2026-12-07)

`apps/ia/tests/fixtures/frontend_model.json` is the frontend's `src/lib/ia/modelo.json` at commit
`577713f`. `frontend_cases.json` holds 18 leads and the output of the frontend's own `predecir()`
for each one. It was generated with Node v24.14.1 and tsx v4.23.15 by a throwaway script
(not committed). The script converts each backend-shaped case into the frontend's `Interesado`
(Spanish channel, contact and stage labels; internal notes as `'Nota interna'`) and calls
`predecir(x, now)`. To regenerate:

1. Clone `SebastianAyala201/posgrado-fisi-crm` and check out `577713f`, outside this repository.
2. Write the cases in backend codes (`stage`, `channel`, `program`, `preferred_contact`,
   `message`, `promo_opt_in`, `created_at`, `first_contacted_at`, `contact_times`,
   `internal_note_times`).
3. Run `npx tsx gen.mts <checkout> cases.json frontend_cases.json` (an `.mts` file, because the
   script uses top-level `await`).

"No aceptó novedades" cannot appear with this model: the contribution of `acepta_promociones`
for a lead without promotions stays under the 0.08 factor threshold. `test_features.py` covers
that text directly.

## Validation log (T050, 2026-12-07)

Run over HTTP against `runserver` on a fresh database in the local PostgreSQL 16 container,
with the non-secret values from `.env.example` (the local `.env` holds only the Gemini key, so
Compose was not used). The production image was built separately (`docker build`): it installs
scikit-learn 1.9.1, image size 616 MB.

| Step | Result |
|---|---|
| Q1 no model | predictions and model card: 503 `model_unavailable` with the Spanish message; overview 200 with the 2027-I row, `interesados_esperados_al_cierre: null` |
| Q2 seed | dry run wrote nothing; seed 4.1 s; second run skipped all 3 cycles; refused with `DEMO_DATA_ALLOWED=false`. History: 2025-II 1000 / 241 / 149, 24.1 %, 31.4 h · 2026-I 1000 / 262 / 174, 26.2 %, 29.9 h · 2026-II 1000 / 268 / 151, 26.8 %, 31.9 h, all `sintetico: true` (same counts as the frontend's `historico-demo.json`) |
| Q3 training | train 2025-II + 2026-I (n 2000, rate 0.252), test 2026-II (n 1000, rate 0.268); ROC AUC: logistic regression 0.781, random forest 0.765, baseline 0.500; threshold 0.30; accuracy 0.716, precision 0.478, recall 0.649, F1 0.551; 25 ROC points; top variables `contactos_14d` +0.89, `log_horas_primera_respuesta` −0.49, `programa_orientacion` −0.46. Published in 2.2 s |
| Q3 projection | after seeding: historical fraction 0.33 at 30.2 % of the calendar, 188 prospects expected at close |
| Q4 predictions | 200 in 0.03 s; 62 leads keyed `PG-…`; 20 `postuló`, 8 `cerrado`, 34 open; ≤ 4 factors; closed leads without `provisional`; `abiertos == alta + media + baja`. A WhatsApp note changed the lead's factors on the next request |
| Q5 access | anonymous 401 on all three; Director and Personal UPG 200 |
| Q6 frontend | passed (T052): see below |

**Observation, demo data**: `seed_demo_data` (001) creates the current cycle's leads at the
moment it runs and logs their contacts right away. On a fresh seed every open lead is therefore
under 14 days old: all are provisional, blended toward the training rate (all `media`), and the
current cycle's median first response is 0.0 h. The rules are correct (they match `modelo.ts`);
the demo looks flat until the leads age. Spreading the demo leads' dates over the past weeks
(with `insert_historical_leads`) would make the "IA y Analítica" page more telling.

**Quality gates (T051, 2026-12-07)**: ruff check and format clean; 975 tests pass, coverage 99 %
(`apps/*`, migrations and tests excluded); `makemigrations --check` clean; `spectacular --validate
--fail-on-warn` clean; `check --deploy` with production settings reports no issues once
`ALLOWED_HOSTS` is set (W020 only when it is empty, as staging sets it).

## End-to-end with the frontend (T052, 2026-12-07)

The frontend's `main` (`SebastianAyala201/posgrado-fisi-crm` at `577713f`) ran with `next dev`,
`NEXT_PUBLIC_API_URL=http://localhost:8000`, against `runserver` with the data from Q2–Q3
(`seed_demo_data`, `seed_demo_history`, `train_model`), driven in a real browser (Playwright).
The frontend has no Turnstile widget yet, so for this run only `registroAApi` sent a placeholder
`turnstile_token` and the backend used `FakeVerifier`. Without a token the backend answers 400, as
designed: the widget is the frontend's one pending change.

| Area | Checked | Result |
|---|---|---|
| 001 public form | registration with program, LinkedIn channel, message, consent | 201, "¡Gracias…" with the `PG-…` code |
| 006 public assistant | suggested question (dates) and a free question (cost) | 200, FAQ answers; no invented price; Gemini off |
| 001 login | wrong password, then Director and Personal UPG | "Usuario o contraseña incorrectos"; both roles enter |
| 001 dashboard | KPIs, funnel, weekly chart, channels, loss reasons, per program, reminders | renders from the API (63 leads) |
| 001 list and detail | new lead with its program, channel, stage and probability; WhatsApp note; Nuevo → Contactado; reminder date | 201 / 200 / 200; history shows actor; factors refresh after the note |
| 001 Kanban | Contactado → No convertido | reason dialog required; 200; database: `lost`, `schedule`, 3 transitions |
| 002 IA y Analítica | projection, per-cycle conversion, call list, model card, confusion matrix, ROC, comparison, importance | all from `/ia/predictions/`, `/ia/model/`, `/reports/overview/`; no console errors |
| 002 no model | model deactivated | 503 shown as "El modelo de predicción aún no está disponible."; overview still renders |

The only console messages were the expected failed responses (401 on a wrong password, 503 with no
model) and a Next.js notice about `scroll-behavior: smooth`.

Notes for the frontend team:

- A lead that nobody has contacted yet shows "Respondido en menos de 1 h": `modelo.ts` uses the time
  elapsed so far as its first-response time (the backend mirrors it for parity). Suggested wording for
  a lead with no first contact: "Aún sin primera respuesta".
- With no model, "Postulantes proyectados" stays on "calculando…"; a dash or "sin modelo" would read better.
- The fresh demo seed makes every open lead provisional at 25 % (see the observation above).
