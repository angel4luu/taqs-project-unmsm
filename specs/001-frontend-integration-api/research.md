# Research: Frontend Integration API (001)

**Date**: 2026-11-30 · **Inputs**: [spec.md](spec.md), [frontend-alignment.md](frontend-alignment.md),
constitution v1.1.0, `docs/architecture/*`, ADR-0001, 0005–0011

Every technical unknown from the plan's Technical Context is resolved below as
Decision / Rationale / Alternatives.

---

## R1. Project layout and apps in this feature

- **Decision**: One Django 5.2 project (`config/`) with apps under `apps/`. Feature 001 creates:
  - `core`: base models, error handler, request ID, logging, health checks
  - `accounts`: custom User, groups, JWT login
  - `catalog`: Program, AdmissionCycle
  - `leads`: Prospect, Lead, StageTransition, FollowUpNote, services and selectors, staff API
  - `intake`: registration API, Turnstile, throttles

  `notifications`, `reporting` and `ia` are created by their own features (003, 002).
- **Rationale**: ADR-0001 and the overview §6 layout and dependency rules. Creating empty apps
  early adds noise without value.
- **Alternatives**: all apps up front (unused code); a single `crm` app (breaks the dependency
  rules).

## R2. Dependencies

| Package | Why | Constitution V justification |
|---|---|---|
| `django~=5.2`, `djangorestframework`, `drf-spectacular` | Stack and OpenAPI | Baseline |
| `djangorestframework-simplejwt` | Staff JWT (ADR-0010) | Chosen in ADR-0003/0010 |
| `django-cors-headers` | CORS for Vercel origins and previews (regex) | Standard; implementing CORS by hand is error-prone |
| `django-environ` | 12-factor settings, `DATABASE_URL` (Render) | Baseline (overview §9) |
| `psycopg[binary]` 3 | PostgreSQL driver | Required |
| `phonenumberslite` | E.164 normalization (region PE) | Domain-model §9 names it. The "lite" build skips geodata. |
| `gunicorn`, `whitenoise` | Serving on Render | Baseline |
| `python-json-logger` | JSON logs | Baseline |
| dev: `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `ruff`, `pre-commit` | ADR-0007/0008 | Baseline |
| dev: `openapi-core` | Contract tests that validate responses against the published schema (ADR-0007) | Test-only. Avoids a hand-written schema-checking helper. |

- **Turnstile verification uses the standard library** (`urllib.request`, 3-second timeout). There
  is no HTTP client dependency for one POST.
- **ADR-0008 (uv + ruff) is confirmed** by this plan, and its status moves to Accepted.

## R3. Staff login with the frontend's payload

- **Decision**:
  - Custom `accounts.User(AbstractUser)` with a unique `email`, used as `USERNAME_FIELD`, and a
    `display_name`.
  - `POST /auth/token/` uses a simplejwt `TokenObtainSerializer` subclass. It accepts the
    frontend's `{username, password}`, treats `username` as the email (case-insensitive), and
    returns `{access, name, role}`.
  - `ACCESS_TOKEN_LIFETIME = 8h`. No refresh endpoint, blacklist or rotation.
  - Login is allowed only for active users who are superusers or members of `Director` or
    `Personal UPG`. Everyone else gets the same generic `401 invalid_credentials` message
    ("Usuario o contraseña incorrectos").
  - `role = "director"` if the user is a superuser or in `Director`, otherwise `"personal"`.
  - Each authenticated request runs simplejwt's `JWTAuthentication`, which loads the user and
    rejects inactive ones, so deactivation takes effect immediately (FR-011).
- **Throttling**: a `login` scope of `5/min` per IP, plus a custom `LoginAccountThrottle` of
  `10/hour` keyed on the normalized email (FR-012). Both use the database cache.
- **Rationale**: no frontend change (A2). The settings match ADR-0010.
- **Alternatives**: DRF TokenAuthentication (stored tokens, no expiry); a session login (needs
  credentialed cross-site cookies, rejected in ADR-0010).

## R4. Quick-add through `POST /registrations/` (FR-019)

- **Decision**: the registration view uses `authentication_classes = [JWTAuthentication]` and
  `permission_classes = [AllowAny]`.
  - **Anonymous request** → public path: Turnstile required, `registrations` throttle
    (`3/min`, `10/hour` per IP).
  - **Authenticated staff request** → manual-entry path: no Turnstile, `consent: true` still
    required (the frontend always sends it; constitution IV), `consent_source = staff`,
    placeholder email domain (`settings.PLACEHOLDER_EMAIL_DOMAIN = "sin-correo.local"`) → `None`,
    channel required, actor recorded, staff throttle (`120/min`).
  - An **invalid or expired** token gets `401`. Only staff send tokens, and the portal then sends
    them back to login.
  - Both paths call the same service, `leads.services.register_lead(data, source, actor)`.
- **Rationale**: the frontend's `AltaModal` already sends the Bearer header through `req()`. One
  service keeps the rules identical (constitution I).
- **Alternatives**: a separate `POST /leads/` endpoint (needs a frontend change, rejected by the
  minimal-change decision).

## R5. Public lead identifier

- **Decision**:
  - `Lead.public_id` = `PG-` + 6 characters drawn with `secrets.choice` from the 31-character
    alphabet `23456789ABCDEFGHJKMNPQRSTUVWXYZ` (no `0/O/1/I/L`). That gives about 8.9 × 10⁸
    values.
  - Uniqueness is guaranteed by a unique constraint, with up to 5 retries on collision.
  - The internal primary key is a UUID and is never serialized.
- **Rationale**: FR-009 (random, non-sequential, safe for duplicates) and B11. The code is short
  enough to read over the phone, and the same value works as the portal's `?id=`.
- **Alternatives**: a UUID as the public id (unreadable as a "código de registro"); sequential
  codes (reveal volume and whether a person existed before).

## R6. Deduplication and races

- **Decision**:
  - Normalization:
    - email: `strip().lower()`, or `None`
    - phone: `phonenumbers.parse(raw, "PE")`, kept only if it is a valid mobile number, stored as
      E.164
  - Matching order: email match → phone match.
    - If the email matches prospect A and the phone matches a different prospect B, reuse **A**
      and set `lead.possible_duplicate = True`.
    - Empty fields of the reused prospect are filled in; existing values are never overwritten.
  - **Database constraints**:
    - `Prospect.email_normalized` unique where not null
    - `Prospect.phone_e164` unique where not null
    - `Lead`: `UniqueConstraint(fields=[prospect, program, cycle],
      condition=~Q(stage__in=[admitted, lost]), nulls_distinct=False)`. PostgreSQL 15+ plus
      Django 5.0+ make "Por definir" (a null program) count as one value.
  - **Races**: the service runs in `transaction.atomic()`. On `IntegrityError` from one of these
    constraints it rolls back to a savepoint and retries the lookup once, finding the row the
    concurrent request created.
  - **Re-registration** of an open lead adds a system note "Se volvió a registrar vía formulario
    web" (or "…registro manual"), updates `last_activity_at`, and returns the existing
    `public_id`.
- **Spec change**: the domain model said to create a *new* prospect on a split match. That would
  violate the unique email constraint and create a third copy of the person. The spec's FR-008 and
  edge case and domain-model §9 were updated in this plan to "reuse the email match + flag".
- **Alternatives**: no unique constraints, with advisory locks (more code, weaker guarantee); a
  new prospect on a split match (needs non-unique email).

## R7. Stage machine and concurrency

- **Decision**:
  - `leads.services.change_stage(lead_public_id, to_stage, actor, loss_reason)`:
    1. `select_for_update()` on the lead row
    2. validate the move against `TRANSITIONS` (a dict that mirrors the frontend's `embudo.ts`)
    3. require a loss reason for `lost`, and drop it for other stages
    4. append a `StageTransition` and update `lead.stage`
    5. set `first_contacted_at` if this is the first move out of `new`
    6. clear `follow_up_at` on `admitted` or `lost`
    7. update `last_activity_at`
  - Disallowed moves raise `InvalidTransition`, mapped to **409** `invalid_transition` with a
    Spanish message such as "No se puede mover de «Nuevo» a «Inscrito».".
  - Concurrent moves are serialized by the lock, and the second one is validated against the
    new state (C13).
  - `StageTransition.is_correction` exists (default `False`) for later reporting (FR-018). No
    undo action yet.
- **Rationale**: domain-model §5 and overview §7.2. 409 already exists in the guidelines' code
  list.
- **Alternatives**: optimistic concurrency with an expected stage (needs a frontend field).

## R8. Lead list size and shape (FR-014, SC-007)

- **Decision**:
  - `GET /leads/` uses `pagination_class = None`, the current cycle by default, and `?cycle=` with
    a cycle code.
  - The selector uses `select_related("prospect", "program")` and
    `prefetch_related(Prefetch("notes", order_by -created_at, select_related author),
    Prefetch("transitions", …))`: 3 queries in total, whatever the size.
  - `first_response_hours` is derived in the serializer (`first_contacted_at − created_at`, one
    decimal).
  - `GZipMiddleware` is enabled. About 1,000 leads ≈ 1–1.5 MB of JSON shrinks to roughly 150 KB.
  - **BREACH**: no CSRF tokens are used for the API, and no secret appears in the body next to
    attacker-controlled input. The login response is never compressed together with reflected
    input (it has none). Risk accepted.
- **Rationale**: A4. The portal derives the dashboard from this list.
- **Alternatives**: pagination (frontend change), or a lighter list plus a detail endpoint (the
  frontend's detail page reads from the list).

## R9. Mutations return the full lead

- **Decision**: `POST /leads/{id}/stage/`, `POST /leads/{id}/notes/` and `PATCH /leads/{id}/`
  return the same `Lead` serializer as the list, after re-fetching through the selector.
- **Rationale**: `mapeo.ts` calls `leadAInteresado()` on these responses.

## R10. Notes and first contact

- **Decision**:
  - `FollowUpNote.kind` takes `whatsapp | call | email | note`. A separate `is_system` field is
    used for automatic entries, which are returned as kind `note` with author "Sistema".
  - The `first_contacted_at` rule (C6): set on the first note of kind `whatsapp`, `call` or
    `email` (not system), or on the first move out of `new`, whichever comes first. A later
    earlier-dated event never moves it back, because events are appended in time order.
  - Body length: 1–2,000 characters after trimming.
- **Rationale**: matches `TIPO_API`. Internal notes are not contacts, which is also how the
  frontend's `modelo.ts` counts.

## R11. Consent

- **Decision**:
  - The request must contain `consent: true`, otherwise `400` with "Debes aceptar el tratamiento
    de tus datos personales.".
  - The server sets `consent_at = now()`, `consent_text_version = settings.CONSENT_TEXT_VERSION`
    (`"v1-2026-11"`) and `consent_source = web_form | staff`.
  - `promo_opt_in` comes from the request (default `false`).
  - On re-registration, consent fields are not overwritten (append-only principle). An opt-in
    change is recorded as a system note.
- **Rationale**: FR-002 and B2.

## R12. Turnstile verifier

- **Decision**:
  - `intake.turnstile.verify(token, remote_ip) -> bool` POSTs to
    `https://challenges.cloudflare.com/turnstile/v0/siteverify` through `urllib` with a 3-second
    timeout.
  - A network error or timeout counts as failure: `400 captcha_failed` with "No pudimos verificar
    que no eres un robot. Intenta de nuevo.", and an outage warning in the log (no personal data).
  - The secret comes from `TURNSTILE_SECRET_KEY`. Local runs use Cloudflare's always-pass test
    secret. Tests use a fake injected through a setting (`TURNSTILE_VERIFIER` dotted path).
- **Rationale**: ADR-0006 (fail closed).

## R13. Errors, throttling and the client IP

- **Decision**: one `core.exceptions.api_exception_handler` produces the envelope
  `{error: {code, message, details?, request_id}}`.

  | Exception | HTTP | `code` | Spanish message |
  |---|---|---|---|
  | `ValidationError` | 400 | `validation_error` | from the validator |
  | `NotAuthenticated` / `AuthenticationFailed` / `InvalidToken` | 401 | `not_authenticated` | "Tu sesión expiró. Vuelve a ingresar." |
  | failed login | 401 | `invalid_credentials` | "Usuario o contraseña incorrectos" |
  | `PermissionDenied` | 403 | `permission_denied` | from the exception |
  | `NotFound` / `Http404` | 404 | `not_found` | "No encontramos el interesado." |
  | `InvalidTransition` | 409 | `invalid_transition` | from the exception |
  | `Throttled` | 429 | `throttled` | from the exception, plus a `Retry-After` header |
  | captcha failure | 400 | `captcha_failed` | from R12 |
  | anything else | 500 | `server_error` | generic |

  `invalid_credentials` is added to the guidelines' code list.
- **Client IP**: `NUM_PROXIES = 1` (env), so DRF reads the real IP from `X-Forwarded-For` behind
  Render's proxy. The cache is `DatabaseCache`, and the start command runs `createcachetable`.
- **Request size**: `DATA_UPLOAD_MAX_MEMORY_SIZE = 10240`. DRF's JSON parser reads the request
  stream directly and bypasses Django's check, so `core.middleware.BodySizeLimitMiddleware`
  enforces the limit on `/api/` (by `Content-Length` and while streaming) and returns 400
  `validation_error` "La solicitud es demasiado grande." in the envelope.

## R14. CORS and security headers

- **Decision**:
  - CORS:
    - `CORS_ALLOWED_ORIGINS` and `CORS_ALLOWED_ORIGIN_REGEXES` come from env (for example
      `^https://posgrado-fisi-crm(-[a-z0-9-]+)?\.vercel\.app$`)
    - methods `GET`, `POST`, `PATCH`, `OPTIONS`; default headers (they include `authorization`
      and `content-type`)
    - `CORS_ALLOW_CREDENTIALS = False`, and CORS only on `^/api/`
  - Staff responses get `Cache-Control: no-store`.
  - Production uses `SECURE_PROXY_SSL_HEADER` and HSTS, and must pass `check --deploy`.
- **Rationale**: C14 and api-guidelines §6.

## R15. Logging and request IDs

- **Decision**:
  - Middleware takes `X-Request-ID` if it is a valid UUID or 8–64 safe characters, otherwise
    generates 8 hex characters. It is stored on the request and a contextvar, and echoed in the
    response header and the error envelope.
  - JSON logs carry `request_id`, path, status and duration only. Request bodies are never logged.
- **Rationale**: overview §9 and constitution IV.

## R16. Container and Render readiness (deployment itself is in feature 005)

- **Decision**:
  - One `Dockerfile` (python:3.12-slim, uv sync from the lockfile, non-root user,
    `collectstatic` at build time).
  - `bin/start-web.sh`: `migrate --noinput` → `createcachetable` → `gunicorn config.wsgi
    --bind 0.0.0.0:${PORT:-8000} --workers 2`. The same script is used locally and on Render,
    which has no pre-deploy command on the free plan (ADR-0011).
  - Docker Compose has `web`, `db` (postgres:16) and `mailpit`. `render.yaml` arrives in 005.
- **Rationale**: overview §8, "local as close to Render as possible".

## R17. Catalog seeding and demo data

- **Decision**:
  - A **data migration** creates:
    - the 7 programs, with the frontend's codes, names, short names, degrees, areas and
      descriptions (copied from `catalogos.ts`)
    - the `Director` and `Personal UPG` groups
    - admission cycle `2027-I` (`is_current = True`)
  - The management command **`seed_demo_data`** (idempotent, refuses to run when
    `DEMO_DATA_ALLOWED` is false) creates:
    - demo users `director@posgrado.demo` and `personal@posgrado.demo`, with the password from
      `DEMO_USER_PASSWORD`. The Director gets `is_staff=True` for back-office catalog access
      (FR-024); Personal UPG does not.
    - about 60 leads spread across stages, with notes and transitions, following the frontend's
      mock distribution: social and web channels with `source=web_form`, WhatsApp leads with
      `source=staff` and the personal user as actor. Never `import` (feature 004).
  - All of it goes through services, so history stays consistent.
  - `@upg` addresses are not used, because Django's email validator requires a dotted domain.
- **Rationale**: FR-023, and a frontend demo that shows realistic data.

## R18. Admin scope

- **Decision**:
  - At `/gestion/`:
    - `UserAdmin` (superuser)
    - `ProgramAdmin` and `AdmissionCycleAdmin` (Director). Changing the current cycle goes through
      `catalog.services.set_current_cycle`.
    - a read-only `LeadAdmin` with read-only notes and transitions inlines (superuser, for
      support)
  - No stage changes and no deletes in the admin.
  - Spanish `verbose_name`s.
- **Rationale**: ADR-0009, FR-024 and FR-028.

## R19. Contract tests

- **Decision**:
  - The published contract is `contracts/openapi.yaml` (hand-written, contract-first).
  - CI generates the schema with drf-spectacular (`--validate --fail-on-warn`), and a test checks
    that the generated paths, methods and component fields **include** everything in
    `contracts/openapi.yaml`.
  - API tests validate actual responses against the generated schema with `openapi-core`.
- **Rationale**: constitution I and III, ADR-0007. It keeps the contract approved by the frontend
  team from drifting.
