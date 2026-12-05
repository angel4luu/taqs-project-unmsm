# Quickstart & Validation: Frontend Integration API (001)

A run-and-verify guide proving the feature works end to end. Shapes are in
[contracts/openapi.yaml](contracts/openapi.yaml), and rules are in [data-model.md](data-model.md).

## Prerequisites

- Docker + Docker Compose, Git, `curl`, `jq`
- Optional, for running without Docker: [uv](https://docs.astral.sh/uv/) and Python 3.12
- Optional: the frontend repo `SebastianAyala201/posgrado-fisi-crm` (Node 20+)

## 1. Start the backend

```bash
cp .env.example .env          # local values: Turnstile test keys, DEMO_DATA_ALLOWED=true
docker compose up --build -d  # web (:8000), db (postgres:16), mailpit (:8025)
docker compose exec web python manage.py seed_demo_data
```

**Expected:**

- `curl -s localhost:8000/health/ready` → `{"status": "ok"}`
- Swagger UI at http://localhost:8000/api/docs/
- The admin at http://localhost:8000/gestion/ accepts the superuser created by `createsuperuser`

## 2. Quality gates (same as CI)

```bash
docker compose exec web uv run ruff check . && docker compose exec web uv run ruff format --check .
docker compose exec web uv run pytest --cov
docker compose exec web uv run python manage.py makemigrations --check --dry-run
docker compose exec web uv run python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yaml
# A one-off random key: the local .env key is deliberately short and would raise security.W009.
docker compose exec -e DJANGO_SETTINGS_MODULE=config.settings.production   -e DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')"   web uv run python manage.py check --deploy
```

**Expected:** everything passes, and `check --deploy` reports no issues. Coverage of every app
under `apps/` is at least 80%. The contract-inclusion test confirms the generated schema covers
`contracts/openapi.yaml`.

## 3. API scenarios (curl)

```bash
API=http://localhost:8000/api/v1
```

**S1. Public registration (US1)**: Turnstile's local test secret accepts any token.

```bash
curl -s -X POST $API/registrations/ -H 'Content-Type: application/json' -d '{
  "first_name":"María","last_name":"Quispe","email":"maria@example.com","phone":"987654321",
  "program":"mia","channel":"instagram","preferred_contact":"whatsapp","message":"Hola",
  "consent":true,"promo_opt_in":false,"turnstile_token":"XXXX.DUMMY.TOKEN.XXXX"}' | jq
```

→ `201 {"id":"PG-……","message":"¡Gracias!…"}`

| # | Variation | Expected |
|---|---|---|
| S1a | Same request again | `201` with the **same** `id`. There is still one open lead, and it has a system note "Se volvió a registrar…". |
| S1b | `"consent": false` | `400 validation_error`, `details.consent` |
| S1c | No `turnstile_token`, or the backend's Turnstile secret set to the always-fail test secret | `400 captcha_failed`. Nothing stored. |
| S1d | `"program":"orientacion"` | `201`. The lead's `program` is `null` in the list. |
| S1e | `"preferred_contact":"email"` with no phone | `201` |
| S1f | `"preferred_contact":"whatsapp"`, phone `"12345"` | `400`, `details.phone` |
| S1g | 4 submissions within a minute from one IP | the 4th gets `429 throttled` with a `Retry-After` header |

**S2. Staff sign-in (US2)**

```bash
TOKEN=$(curl -s -X POST $API/auth/token/ -H 'Content-Type: application/json' \
  -d '{"username":"personal@posgrado.demo","password":"'"$DEMO_USER_PASSWORD"'"}' | jq -r .access)
```

→ `{"access":"…","name":"…","role":"personal"}`. A wrong password gives `401
invalid_credentials`. A request with no or an expired token on `/leads/` gives `401
not_authenticated`. Deactivating the user in the admin makes the next request with the same
token return `401`.

**S3. Funnel (US3)**

```bash
curl -s $API/leads/ -H "Authorization: Bearer $TOKEN" | jq 'length, .[0] | keys'
ID=$(curl -s $API/leads/ -H "Authorization: Bearer $TOKEN" | jq -r '[.[]|select(.stage=="new")][0].id')
curl -s -X POST $API/leads/$ID/stage/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"stage":"contacted","loss_reason":""}' | jq '.stage, .first_contacted_at, .transitions[0]'
```

| # | Step | Expected |
|---|---|---|
| S3a | The list | An array (not paginated) of the current cycle. Each item has every `Lead` field, including `notes` and `transitions` newest first. |
| S3b | `new → contacted` | `200`, the updated lead, `first_contacted_at` set, a new transition with the actor's name |
| S3c | `contacted → admitted` | `409 invalid_transition`, nothing changed |
| S3d | `→ lost` without a reason, then with `"loss_reason":"cost"` | `400`, then `200`, with `follow_up_at` cleared |
| S3e | `lost → follow_up` (reopen) | `200`, `loss_reason` null |
| S3f | Walk another lead `new → … → admitted` | Every step is in `transitions`. Any further move gets `409`. |
| S3g | Quick-add: `POST /registrations/` **with** the Bearer token, email `987111222@sin-correo.local`, no Turnstile | `201`. The lead's `email` is `null`, and it was created via staff. |

**S4. Notes and follow-up (US4)**

```bash
curl -s -X POST $API/leads/$ID/notes/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"kind":"call","body":"Se envió el brochure."}' | jq '.notes[0], .last_activity_at'
curl -s -X PATCH $API/leads/$ID/ -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"follow_up_at":"2027-01-20T14:00:00Z"}' | jq .follow_up_at
```

→ The note is first in `notes`, with `author` set. A `note` kind on a never-contacted lead
leaves `first_contacted_at` null. An empty body gets `400`.

**S5. Cross-cutting**

- Every error body matches `{"error":{"code","message","request_id"}}`, and `request_id` equals
  the `X-Request-ID` header.
- A CORS preflight from `http://localhost:3000` (configured) returns
  `Access-Control-Allow-Origin`. One from `https://evil.example` does not.
- `docker compose logs web` contains no names, emails or phone numbers after S1–S4.

## 4. End to end with the frontend (SC-001)

```bash
# in the frontend repo, with the Turnstile widget added (the only required change)
echo 'NEXT_PUBLIC_API_URL=http://localhost:8000' > .env.local
echo 'NEXT_PUBLIC_TURNSTILE_SITE_KEY=1x00000000000000000000AA' >> .env.local   # Cloudflare test key
npm install && npm run dev   # http://localhost:3000
```

1. Submit the public form. The success panel shows "Código de registro PG-……".
2. `/portal/login/` with `personal@posgrado.demo`. The dashboard shows seeded and new prospects.
3. Interesados: search, filter, and "Registrar" a WhatsApp prospect (quick-add). The detail page
   opens.
4. Embudo: drag a card `nuevo → contactado`. Move one to "No convertido" with a reason, then
   reopen it from the detail page.
5. Ficha: add a "Llamada" interaction, set "Fecha del próximo seguimiento", and check the history
   tab.
6. Reload the page. Everything persists, and the browser console has no errors. "IA y Analítica"
   shows its error state until feature 002.

## Validation log

### 2026-12-05: Phase 7 (T079), branch `001-fase1-setup`

**Quality gates (§2), in `docker compose`:** all pass. 511 tests passed, no xfail left (the
whole-contract test, T073, now runs normally). `ruff check` and `ruff format --check` are clean,
`makemigrations --check` finds no changes and `spectacular --validate --fail-on-warn` is clean.
`check --deploy` with production settings and a long random key reports no issues. Coverage
without migrations and tests: `core` 97%, `accounts` 98%, `catalog` 100%, `leads` 99%,
`intake` 100%.

**API scenarios S1–S5 (§3), against the running `docker compose` stack:** 35/35 checks
passed, scripted with Python instead of curl and jq.

- S1, S1a–S1g: 201 with a `PG-` id, the same id on a repeat plus the "Se volvió a registrar…"
  note, 400 `validation_error` for consent and phone, 400 `captcha_failed` without a token
  (real Cloudflare test secret), `program: null` for `orientacion`, email only is accepted, and
  the 4th request in a minute gets 429 with `Retry-After`.
- S2: wrong password gives 401 `invalid_credentials`. Sign-in returns `access`, `name` and
  `role`. No token gives 401 `not_authenticated`.
- S3a–S3g: an unpaginated array with `Cache-Control: no-store`. `new→contacted` sets
  `first_contacted_at`. `contacted→admitted` gets 409. `lost` needs a reason and clears
  `follow_up_at`. Reopening works. A full walk to `admitted` has 7 transitions, and any later
  move gets 409. Quick-add with the token and no Turnstile gives 201 with `email: null`.
- S4: the note comes first, with an author. An internal note leaves `first_contacted_at` null.
  An empty body gets 400. `follow_up_at` is set.
- S5: the error bodies for 400, 401, 404, 409 and 429 have `request_id` equal to `X-Request-ID`.
  The CORS preflight from `http://localhost:3000` is allowed, and the one from
  `https://evil.example` gets no CORS headers. `docker compose logs web` for the run has
  1,349 lines, with no names, emails, phones or note text.

**Timings (SC-002, SC-007):** measured over HTTP from the host, 40 requests each, after 3
warm-up requests. The server was the same image with production settings (`DEBUG` off,
gunicorn with 2 workers), the fake Turnstile verifier and raised throttles, running on a
throwaway database. That database held 1,000 current-cycle leads (62 seeded plus 938 bulk
loaded), about 2,900 notes and 3,000 transitions, and was dropped afterwards.

| Request | Median | p95 | Max | Target |
|---|---|---|---|---|
| `GET /api/v1/leads/`: 1,000 leads, 1.2 MiB uncompressed | 867 ms | 1,007 ms | 1,015 ms | < 2 s (SC-007) ✅ |
| `POST /api/v1/registrations/` | 47 ms | 85 ms | 95 ms | < 1 s (SC-002) ✅ |

`tests/contract/test_performance.py` keeps the list at 5 queries at this size: 3 for data,
plus the JWT user and the user's groups.

**Frontend end to end (§4, SC-001): not run yet.** The frontend repo was not available on the
machine used for this run, and it still needs the Turnstile widget. Steps 1–6 of §4 (screens
checked, browser console errors) must still be run and recorded here before SC-001 can be
marked as met.

Note: a `web` container started before the Phase 6 edits had loaded partly edited modules, and
`/health/ready` returned 500 until `docker compose restart web`. Gunicorn does not reload code,
so restart `web` after pulling or editing code.
