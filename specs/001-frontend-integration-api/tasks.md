---

description: "Task list for feature 001-frontend-integration-api"
---

# Tasks: Frontend Integration API

**Input**: Design documents from `/specs/001-frontend-integration-api/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml),
[quickstart.md](quickstart.md), [frontend-alignment.md](frontend-alignment.md) §3

**Tests**: REQUIRED. Constitution III makes tests mandatory and test-first for transitions,
deduplication and permissions, with contract tests for every endpoint, PostgreSQL only, and
≥ 80% coverage of domain apps. Within each story, write the test tasks first and confirm they
FAIL before starting the implementation tasks.

**Organization**: Tasks are grouped by user story so each story can be built and checked on its
own. Decision references (R1–R19) point to [research.md](research.md).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task belongs to (US1–US4)
- Paths are relative to the repository root (single Django project, plan.md "Source Code")

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project skeleton, tooling, container and CI. Exit check: the Phase 1 checkpoint and quickstart §2 (gates).

- [x] T001 Create `pyproject.toml` with uv (Python 3.12, `.python-version`) and dependencies from R2: `django~=5.2`, `djangorestframework`, `drf-spectacular`, `djangorestframework-simplejwt`, `django-cors-headers`, `django-environ`, `psycopg[binary]>=3`, `phonenumberslite`, `gunicorn`, `whitenoise`, `python-json-logger`; dev group: `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `openapi-core`, `ruff`, `pre-commit`; then run `uv lock` to produce `uv.lock`
- [x] T002 Create the Django project skeleton: `manage.py`, `config/__init__.py`, `config/urls.py`, `config/wsgi.py`, `config/asgi.py`, and empty `apps/__init__.py` (no apps yet)
- [x] T003 Configure ruff (lint + format, line length 100, target py312, isort rules) and pytest (`DJANGO_SETTINGS_MODULE=config.settings.test`, `--reuse-db`, coverage sources `apps`, `fail_under` enforced per CI) in `pyproject.toml`
- [x] T004 [P] Create `.pre-commit-config.yaml` with ruff check, ruff format, end-of-file and trailing-whitespace hooks
- [x] T005 [P] Create `.env.example` with every setting and safe local values: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DATABASE_URL`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS=http://localhost:3000`, `CORS_ALLOWED_ORIGIN_REGEXES`, `TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA` (Cloudflare always-pass test secret), `TURNSTILE_VERIFIER`, `CONSENT_TEXT_VERSION=v1-2026-11`, `PLACEHOLDER_EMAIL_DOMAIN=sin-correo.local`, `NUM_PROXIES=1`, `DEMO_DATA_ALLOWED=true`, `DEMO_USER_PASSWORD`, `EMAIL_URL` (mailpit); confirm `.env` is in `.gitignore`
- [x] T006 Create `config/settings/base.py` reading env with django-environ (`DATABASE_URL`, secrets, hosts), `INSTALLED_APPS` (django, rest_framework, drf_spectacular, corsheaders, `apps.core`, `apps.accounts`), `AUTH_USER_MODEL = "accounts.User"`, `LANGUAGE_CODE = "es-pe"`, `TIME_ZONE = "America/Lima"`, `USE_TZ = True`, `DATA_UPLOAD_MAX_MEMORY_SIZE = 10240` (R13), `CACHES` = `DatabaseCache` table `cache_table`, whitenoise, `GZipMiddleware` (R8), and the custom settings `CONSENT_TEXT_VERSION`, `PLACEHOLDER_EMAIL_DOMAIN`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_VERIFIER`, `DEMO_DATA_ALLOWED`
- [x] T018 Create the `core` app in `apps/core/` (`apps.py`, `models.py` with abstract `TimeStampedModel`: UUID primary key, `created_at`, `updated_at`, all UTC) and register it in `config/settings/base.py`
- [x] T022 Create the `accounts` app with `accounts.User(AbstractUser, core.TimeStampedModel)` (UUID primary key, data-model.md) in `apps/accounts/models.py`: `email` unique (stored lowercase, case-insensitive unique), `USERNAME_FIELD = "email"`, `REQUIRED_FIELDS = ["display_name"]`, `display_name` str ≤ 100 required, `username` kept and set equal to the email; a custom manager for `create_user`/`create_superuser`; initial migration
- [x] T007 [P] Create `config/settings/local.py` (DEBUG on, mailpit SMTP), `config/settings/test.py` (fast password hasher, `TURNSTILE_VERIFIER` = fake, throttle rates overridable, locmem email) and `config/settings/production.py` (DEBUG off, `SECURE_PROXY_SSL_HEADER`, HSTS, secure cookies, `SECURE_SSL_REDIRECT`, so `check --deploy` passes) per R14
- [x] T008 [P] Create `Dockerfile` (python:3.12-slim, `uv sync --frozen --no-dev` from the lockfile, non-root user, `collectstatic` at build time) and `bin/start-web.sh` (`migrate --noinput` → `createcachetable` → `gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 2`), executable (R16)
- [x] T009 [P] Create `docker-compose.yml` with `web` (build `.`, mounts source, env from `.env`, port 8000, runs `bin/start-web.sh` with dev deps installed), `db` (`postgres:16`, healthcheck, volume) and `mailpit` (ports 1025/8025)
- [x] T010 Create `.github/workflows/ci.yml` running on every PR against a `postgres:16` service: `uv sync`, `ruff check .`, `ruff format --check .`, `pytest --cov=apps` followed by `coverage report --fail-under=80 --include="apps/*" --omit="*/migrations/*,*/tests/*"` (constitution III: all domain apps, i.e. `core`, `accounts`, `catalog`, `leads`, `intake`), `makemigrations --check --dry-run`, `spectacular --validate --fail-on-warn`, and `check --deploy` with production settings (quickstart §2); also create `tests/test_smoke.py`, which creates a user and a superuser in PostgreSQL, so pytest collects at least one test in this phase

**Checkpoint**: `docker compose up --build` starts the web container against Postgres; CI passes (smoke test only).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Error envelope, request IDs, logging, health checks, the User model and roles, the catalog,
the lead data model, the schema and the contract-inclusion test. Exit check: Swagger lists the
contract paths.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

### Tests for Foundational (write first, must fail)

- [x] T011 [P] Write tests for the error envelope in `apps/core/tests/test_exceptions.py`: each row of the R13 table (`ValidationError`→400 `validation_error` with `details`, `NotAuthenticated`/`AuthenticationFailed`/`InvalidToken`→401 `not_authenticated` "Tu sesión expiró. Vuelve a ingresar.", `PermissionDenied`→403 `permission_denied`, `Http404`→404 `not_found` "No encontramos el interesado.", `Throttled`→429 `throttled` with `Retry-After`, unhandled→500 `server_error`) produces `{"error":{"code","message","request_id"}}`, and `request_id` equals the `X-Request-ID` response header
- [x] T012 [P] Write tests for the request-ID middleware in `apps/core/tests/test_request_id.py`: a valid incoming `X-Request-ID` (UUID or 8–64 safe characters) is echoed; an invalid or missing one is replaced with 8 hex characters. In the same file, test the body-size limit: a `POST` to an `/api/` path with `Content-Length` over 10,240 bytes gets 400 `validation_error` in the envelope ("La solicitud es demasiado grande.") before any view or parser runs
- [x] T013 [P] Write tests for health checks in `apps/core/tests/test_health.py`: `GET /health/live` → 200 `{"status":"ok"}` with no DB access; `GET /health/ready` → 200 `{"status":"ok"}` when the DB answers and 503 when it does not
- [x] T014 [P] Write tests for roles in `apps/accounts/tests/test_services.py`: `role_for(user)` returns `"director"` for superusers and members of `Director`, `"personal"` for members of `Personal UPG`, `None` otherwise; email is stored lowercase and is unique case-insensitively
- [x] T015 [P] Write tests for the catalog in `apps/catalog/tests/test_catalog.py`: the seed migration creates exactly the 7 programs `mgti, msw, mia, madi, mcs, dis, ddt`, the groups `Director` and `Personal UPG`, and cycle `2027-I` with `is_current = True`; the partial unique constraint rejects a second current cycle; `set_current_cycle(cycle)` leaves exactly one current cycle; `registration_opens ≤ registration_closes` is enforced
- [x] T016 [P] Write tests for the lead data model in `apps/leads/tests/test_models.py`: Prospect check `email_normalized IS NOT NULL OR phone_e164 IS NOT NULL`; unique `email_normalized` and `phone_e164` where not null; Lead check `(stage = 'lost') = (loss_reason IS NOT NULL)`; the one-open-lead `UniqueConstraint(prospect, program, cycle, condition=~Q(stage__in=[admitted, lost]), nulls_distinct=False)` rejects a second open lead including when `program` is null, and allows a new lead once the first is `admitted` or `lost`; `StageTransition.save()` and `FollowUpNote.save()` refuse updates of existing rows
- [x] T017 [P] Write the contract-inclusion test in `tests/contract/test_schema_includes_contract.py`: generate the schema with drf-spectacular and assert that every path, method, request/response component and component property in `specs/001-frontend-integration-api/contracts/openapi.yaml` exists in the generated schema with the same type, enum values and nullability (R19). Mark it `@pytest.mark.xfail(strict=False, reason="endpoints land in US1–US4; mark removed in T073")` so CI stays green until every endpoint exists; the component and enum checks (`Stage`, `Channel`, `ContactMethod`, `NoteKind`, `LossReason`, `ErrorEnvelope`) go in a separate, unmarked test that must pass from Phase 2

### Implementation for Foundational

- [x] T019 Implement `apps/core/middleware.py` (`RequestIDMiddleware`: accept or generate the ID per R15, store on `request.request_id` and a contextvar, set the `X-Request-ID` response header) and `apps/core/logging.py` (JSON formatter via python-json-logger with a filter adding `request_id`; an access-log middleware logging only method, path, status and duration, never bodies); add `BodySizeLimitMiddleware` to `apps/core/middleware.py`, which rejects any `/api/` request whose `Content-Length` (or streamed body) exceeds `DATA_UPLOAD_MAX_MEMORY_SIZE` (10,240 bytes) with a 400 `validation_error` envelope "La solicitud es demasiado grande.", because DRF's JSON parser reads the stream directly and bypasses Django's own limit (R13); wire `LOGGING` and `MIDDLEWARE` in `config/settings/base.py`
- [x] T020 Implement `apps/core/exceptions.py` with `api_exception_handler` mapping per the R13 table, the domain exceptions `InvalidTransition` (409 `invalid_transition`) and `CaptchaFailed` (400 `captcha_failed`), Spanish messages, `details` as `{field: [messages]}` for validation errors, and a `Retry-After` header for throttling; set `REST_FRAMEWORK["EXCEPTION_HANDLER"]`, `DEFAULT_PERMISSION_CLASSES = [IsAuthenticated]` (interim; T052 replaces it with `IsStaffRole` for deny-by-default per FR-013), `DEFAULT_AUTHENTICATION_CLASSES = [JWTAuthentication]`, `NUM_PROXIES` from env and `DEFAULT_SCHEMA_CLASS` (drf-spectacular) in `config/settings/base.py`; add `handler404`/`handler500` JSON views in `config/urls.py` for non-DRF paths under `/api/`
- [x] T021 Implement `apps/core/views.py` health views `live` and `ready` and route them at `/health/live` and `/health/ready` in `config/urls.py`
- [x] T023 Implement `role_for(user) -> "director" | "personal" | None` in `apps/accounts/services.py` and a data migration `apps/accounts/migrations/0002_groups.py` creating the groups `Director` and `Personal UPG`
- [x] T024 [P] Register `UserAdmin` (superuser only, `display_name`, groups, `is_active`, Spanish `verbose_name`s) in `apps/accounts/admin.py` (R18)
- [x] T025 Create the `catalog` app: `Degree` TextChoices (`maestria, doctorado, diplomado`: Maestría, Doctorado, Diplomado) and models in `apps/catalog/models.py` — `Program` (`code` slug ≤ 20 unique, `name` ≤ 200, `short_name` ≤ 80, `degree`, `area` ≤ 50, `description` text, `brochure_url` URL blank, `active` default true) and `AdmissionCycle` (`code` ≤ 10 unique, `registration_opens`, `registration_closes`, `is_current` with a partial unique constraint on `is_current = true` and a check `registration_opens <= registration_closes`); initial migration
- [x] T026 Implement `set_current_cycle(cycle)` and `get_current_cycle()` in `apps/catalog/services.py`/`apps/catalog/selectors.py`, and a data migration `apps/catalog/migrations/0002_seed_catalog.py` creating the 7 programs with the codes, names, short names, degrees, areas and descriptions copied from the frontend's `catalogos.ts` (scratchpad clone of `SebastianAyala201/posgrado-fisi-crm`), and cycle `2027-I` (`is_current = True`) (R17)
- [x] T027 [P] Register `ProgramAdmin` and `AdmissionCycleAdmin` in `apps/catalog/admin.py`, available to superusers and the `Director` group (model permissions granted to the group in a data migration), with a "Marcar como proceso actual" action that calls `catalog.services.set_current_cycle`; no delete action (R18, FR-024)
- [x] T028 Create the `leads` app with `apps/leads/domain.py`: TextChoices `Stage` (`new, contacted, follow_up, enrolled, exam, interview, admitted, lost`: Nuevo, Contactado, En seguimiento, Inscrito, Examen, Entrevista, Admitido, No convertido), `Channel` (`facebook, instagram, linkedin, tiktok, whatsapp, web, referral`), `ContactMethod` (`whatsapp, email, phone`: WhatsApp, Correo, Llamada), `NoteKind` (`whatsapp, call, email, note`: WhatsApp, Llamada, Correo, Nota interna), `LossReason` (`cost, schedule, other_university, requirements, postponed, unresponsive`: Costo del programa, Horarios no compatibles, Eligió otra universidad, No cumple requisitos, Postergó para otro proceso, Dejó de responder), `ConsentSource` and `CreatedVia` (`web_form, staff, import`), `CLOSED_STAGES = {admitted, lost}`, and the `TRANSITIONS` dict exactly as data-model.md "State machine"
- [x] T029 Implement the models in `apps/leads/models.py` with an initial migration, exactly per data-model.md: `Prospect` (`first_name`/`last_name` ≤ 100, `email_normalized` ≤ 254 null unique-where-not-null, `phone_e164` ≤ 16 null unique-where-not-null, `consent_at`, `consent_text_version` ≤ 20, `consent_source`, `promo_opt_in` default false, `anonymized_at` null, check "email or phone"); `Lead` (`public_id` str 9 unique, `prospect`/`program` (null)/`cycle` FKs PROTECT, `stage` default `new`, `loss_reason` null, `channel`, `channel_detail` ≤ 200 blank, `utm_source`/`utm_medium`/`utm_campaign` ≤ 100 blank, `preferred_contact` default `whatsapp`, `message` text ≤ 500 blank, `created_via`, `created_by`/`assigned_to` FK User null, `first_contacted_at` null, `last_activity_at`, `follow_up_at` null, `possible_duplicate` default false, `confirmation_sent_at` null; the one-open-lead unique constraint with `nulls_distinct=False`; the lost/loss-reason check; index `(cycle, created_at)`); `StageTransition` (`lead` FK PROTECT `related_name="transitions"`, `from_stage` null, `to_stage`, `loss_reason` null, `actor` FK User null, `actor_label` ≤ 100, `is_correction` default false); `FollowUpNote` (`lead` FK PROTECT `related_name="notes"`, `kind`, `is_system` default false, `body` text, `author` FK User null, `author_label` ≤ 100). `StageTransition.save()` and `FollowUpNote.save()` raise if the row already exists; `delete()` raises on both
- [x] T030 [P] Create factories in `apps/leads/tests/factories.py`, `apps/accounts/tests/factories.py` and `apps/catalog/tests/factories.py` (UserFactory with `director`/`personal` traits, ProgramFactory, AdmissionCycleFactory, ProspectFactory, LeadFactory), plus shared fixtures in `conftest.py` at the repository root (`api_client`, `staff_client(role)` issuing a JWT, `current_cycle`, `fake_turnstile`)
- [x] T031 Configure drf-spectacular in `config/settings/base.py` (`TITLE`, `VERSION = "1.0.0"`, `COMPONENT_SPLIT_REQUEST = True`, bearer security scheme, `ENUM_NAME_OVERRIDES` so enums are named `Stage`, `Channel`, `ContactMethod`, `NoteKind`, `LossReason`) and route `/api/schema/` and `/api/docs/` (Swagger UI) in `config/urls.py`; mount the empty API router at `/api/v1/` and the admin at `/gestion/`
- [x] T032 Create `apps/core/api/serializers.py` with `ErrorEnvelopeSerializer` and a reusable `extend_schema` response set (400/401/404/409/429) so every view documents the `ErrorEnvelope` from the contract

**Checkpoint**: T011–T017 pass except the contract-inclusion test (it passes once US1–US4 add their endpoints). `/api/docs/` loads, `/health/ready` is OK, the admin shows users, programs and cycles.

---

## Phase 3: User Story 1 - Prospect registers interest from the public site (Priority: P1) 🎯 MVP

**Goal**: anonymous `POST /api/v1/registrations/` stores a prospect and an open lead in `new` with consent,
channel and program, verifies Turnstile, deduplicates, throttles, and returns `{id, message}`.

**Independent Test**: quickstart S1 and S1a–S1g.

### Tests for User Story 1 (write first, must fail)

- [x] T033 [P] [US1] Write normalization tests in `apps/leads/tests/test_normalization.py`: `normalize_email(" Ana@X.com ")` → `"ana@x.com"`, blank → `None`; `normalize_phone` accepts `"987654321"`, `"+51 987 654 321"`, `"51987654321"` → `"+51987654321"`; rejects `"12345"`, a landline, and non-PE numbers → `None`
- [x] T034 [P] [US1] Write `register_lead` service tests in `apps/leads/tests/test_services_register.py`: new prospect + lead in `new` with `consent_at` set by the server, `consent_text_version == "v1-2026-11"`, `consent_source = web_form`, `created_via = web_form`, a creation `StageTransition` (`from_stage = None`, `to_stage = new`, `actor_label = "Formulario web"`), `last_activity_at` set, `public_id` matching `^PG-[2-9A-HJKMNP-Z]{6}$`; `orientacion` → `program = None`; inactive program rejected; dedup by email only, phone only and both (SC-004): existing open lead is returned with `created = False`, a system note "Se volvió a registrar vía formulario web", refreshed `last_activity_at`, and no prospect field overwritten (empty ones filled); split match (email → A, phone → B) reuses A and sets `possible_duplicate = True`; a closed (`lost`/`admitted`) lead allows a new lead for the same program; consent fields never overwritten on re-registration and a `promo_opt_in` change adds a system note; an `IntegrityError` race is retried once and returns the concurrently created lead; a `public_id` collision is retried
- [x] T035 [P] [US1] Write Turnstile adapter tests in `apps/intake/tests/test_turnstile.py`: success → `True`; Cloudflare `success: false` → `False`; network error and 3-second timeout → `False` with a warning log that contains no token or personal data; the `TURNSTILE_VERIFIER` setting swaps in the fake
- [x] T036 [P] [US1] Write anonymous registration API tests in `apps/intake/tests/test_api_registration.py`, validating every response against the schema with openapi-core: S1 → 201 `{id, message}`; S1a same request → 201 with the same `id`; S1b `consent: false` → 400 `validation_error` with `details.consent` "Debes aceptar el tratamiento de tus datos personales."; S1c missing/invalid token → 400 `captcha_failed` and nothing stored; S1d `orientacion` → 201; S1e email contact without phone → 201; S1f WhatsApp with `"12345"` → 400 `details.phone` "Celular de 9 dígitos que empiece con 9"; missing email → 400 "Revisa tu correo"; names < 2 or > 100 chars, message > 500 chars, unknown channel ("Canal no válido"), unknown program ("Elige un programa o la opción de orientación") → 400; body > 10 KB → 400; absent `channel` stored as `web`; S1g the 4th request in a minute from one IP → 429 `throttled` with `Retry-After`; logs captured during the test contain no name, email or phone

### Implementation for User Story 1

- [x] T037 [P] [US1] Implement `normalize_email(str) -> str | None` and `normalize_phone(str) -> str | None` (phonenumbers region `PE`, valid mobile only, E.164) in `apps/leads/normalization.py`
- [x] T038 [P] [US1] Implement `generate_public_id()` in `apps/leads/domain.py`: `"PG-"` + 6 characters from `23456789ABCDEFGHJKMNPQRSTUVWXYZ` via `secrets.choice` (R5)
- [x] T039 [US1] Implement `register_lead(data, *, source, actor=None) -> RegistrationResult(lead, created)` in `apps/leads/services.py` per R6/R11: one `transaction.atomic()`; normalize; match email then phone; split match → reuse email prospect + `possible_duplicate`; fill empty prospect fields only; create prospect with server-stamped consent (`settings.CONSENT_TEXT_VERSION`, `consent_source` from `source`); find an open lead for (prospect, program, cycle = current) → add a system note ("Se volvió a registrar vía formulario web" or "…vía registro manual"), touch `last_activity_at`, return `created=False`; otherwise create the lead (`created_via`, `created_by = actor`, `public_id` with up to 5 retries) and its creation transition (`actor_label` = actor's `display_name` or "Formulario web"); on `IntegrityError` from the dedup constraints, roll back to a savepoint and retry the lookup once; also add internal helper `_add_system_note(lead, body)`
- [x] T040 [P] [US1] Implement `apps/intake/turnstile.py`: `verify(token, remote_ip) -> bool` posting to `https://challenges.cloudflare.com/turnstile/v0/siteverify` through `urllib.request` with a 3-second timeout, failing closed; `FakeVerifier` (accepts any non-empty token except `"fail"`); `get_verifier()` resolving `settings.TURNSTILE_VERIFIER` (R12)
- [x] T041 [P] [US1] Implement throttles in `apps/intake/throttles.py`: `RegistrationBurstThrottle` (`3/min`) and `RegistrationSustainedThrottle` (`10/hour`) per IP, applied only to anonymous requests, and `StaffRegistrationThrottle` (`120/min`) per user for authenticated ones; rates in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` in `config/settings/base.py`
- [x] T042 [US1] Implement `RegistrationSerializer` in `apps/intake/api/serializers.py` with the `RegistrationRequest` fields and the data-model.md validation table (Spanish messages verbatim): names 2–100 trimmed; email valid and required for anonymous; phone valid PE mobile, required unless `preferred_contact = email`; `program` ∈ active codes ∪ {`orientacion`}; `channel` ∈ `Channel`, default `web`; `message` ≤ 500; `consent` must be true; `promo_opt_in` default false; UTM fields ≤ 100; `turnstile_token`
- [x] T043 [US1] Implement `RegistrationView` in `apps/intake/api/views.py` (`authentication_classes = [JWTAuthentication]`, `permission_classes = [AllowAny]` declared explicitly): anonymous path validates, calls the verifier (raise `CaptchaFailed` on failure, before storing anything), calls `register_lead(source=web_form)`, returns 201 `{"id": public_id, "message": "¡Gracias! Te contactaremos pronto."}` for new and duplicate alike; document with `extend_schema`; route `POST /api/v1/registrations/` in `apps/intake/api/urls.py` and include it in `config/urls.py`
- [x] T044 [US1] Add a log-safety check to `apps/intake/tests/test_api_registration.py`: run S1 with `caplog` at DEBUG and assert none of the submitted name, email or phone appears (FR-027)

**Checkpoint**: quickstart S1–S1g pass with curl; the public form works against the backend with the Turnstile widget.

---

## Phase 4: User Story 2 - Staff sign in to the portal with their role (Priority: P1)

**Goal**: `POST /api/v1/auth/token/` accepts `{username, password}` and returns `{access, name, role}`;
8-hour JWT; throttled; deactivated users refused; CORS for the frontend origins.

**Independent Test**: quickstart S2 and the CORS lines of S5.

### Tests for User Story 2 (write first, must fail)

- [x] T045 [P] [US2] Write login API tests in `apps/accounts/tests/test_api_token.py` (openapi-core validated): `personal@posgrado.demo` → 200 `{access, name, role: "personal"}`; a Director and a superuser → `role: "director"`; email matched case-insensitively; wrong password, unknown email, inactive user and a user with no role group → 401 `invalid_credentials` "Usuario o contraseña incorrectos" with identical bodies; the token's `exp` is 8 hours after issue; no refresh endpoint exists; 6th attempt in a minute from one IP → 429; 11th attempt in an hour for one account from different IPs → 429
- [x] T046 [P] [US2] Write auth-enforcement tests in `apps/accounts/tests/test_auth_enforcement.py` against a test-only probe view (`apps/accounts/tests/urls_probe.py`, a `StaffAPIView` with the default permissions, loaded with `@pytest.mark.urls`), so the checks run before the US3 endpoints exist: no token, a malformed token, an expired token and a token of a since-deactivated user each get 401 `not_authenticated`; an active user with no role group gets 403 `permission_denied`; `personal` and `director` tokens both get 200 (FR-013 role matrix). The sweep over every real staff endpoint is in T074
- [x] T047 [P] [US2] Write CORS tests in `apps/core/tests/test_cors.py`: preflight from `http://localhost:3000` and from an origin matching `CORS_ALLOWED_ORIGIN_REGEXES` returns `Access-Control-Allow-Origin` and allows `GET, POST, PATCH, OPTIONS` with `authorization` and `content-type`; `https://evil.example` gets no CORS headers; `Access-Control-Allow-Credentials` is never sent; non-`/api/` paths get no CORS headers

### Implementation for User Story 2

- [x] T048 [US2] Configure simplejwt in `config/settings/base.py`: `ACCESS_TOKEN_LIFETIME = timedelta(hours=8)`, no refresh/rotation/blacklist, `USER_ID_FIELD = "id"`, `AUTH_HEADER_TYPES = ("Bearer",)`, `UPDATE_LAST_LOGIN = True`
- [x] T049 [US2] Implement `StaffTokenSerializer` (subclass of simplejwt `TokenObtainSerializer`) in `apps/accounts/api/serializers.py`: reads `username` as the email (lowercased), authenticates, refuses inactive users and users with `role_for(user) is None` with the same `invalid_credentials` error, returns `{"access": str(AccessToken.for_user(user)), "name": user.display_name, "role": role}`
- [x] T050 [US2] Implement `LoginAccountThrottle` (`10/hour`, keyed on the normalized email from the request body) in `apps/accounts/throttles.py` and use the `login` scope (`5/min` per IP) via `ScopedRateThrottle`; rates in `config/settings/base.py`
- [x] T051 [US2] Implement `StaffTokenView` in `apps/accounts/api/views.py` (`AllowAny` explicit, no authentication classes, both throttles, raises an `AuthenticationFailed` subclass mapped to `invalid_credentials` by `core.exceptions`), documented with `extend_schema`; route `POST /api/v1/auth/token/` in `apps/accounts/api/urls.py`
- [x] T052 [US2] Implement `IsStaffRole` permission in `apps/core/permissions.py` (authenticated and `role_for(user)` is not `None`; both `personal` and `director` pass, per the FR-013 role matrix), make it the DRF default permission in `config/settings/base.py` (replacing the interim `IsAuthenticated` from T020), and add `Cache-Control: no-store` to staff responses via a mixin `StaffAPIView` in the same module
- [x] T053 [US2] Configure django-cors-headers in `config/settings/base.py` per R14: `CORS_ALLOWED_ORIGINS` and `CORS_ALLOWED_ORIGIN_REGEXES` from env, `CORS_ALLOW_METHODS = ["GET", "POST", "PATCH", "OPTIONS"]`, default headers, `CORS_ALLOW_CREDENTIALS = False`, `CORS_URLS_REGEX = r"^/api/.*$"`, middleware placed before `CommonMiddleware`

**Checkpoint**: quickstart S2 passes; the portal sign-in screen works and shows the name and role.

---

## Phase 5: User Story 3 - Staff work the funnel (Priority: P2)

**Goal**: `GET /api/v1/leads/` (unpaginated current cycle, 3 queries), `POST /api/v1/leads/{id}/stage/`
with the state machine, quick-add through `POST /registrations/` with a staff token, and `seed_demo_data`.

**Independent Test**: quickstart S3a–S3g; then the portal's dashboard, list, Kanban and detail work with seeded data.

**Depends on**: US1 (`register_lead` and the registration view are reused for quick-add and seeding) and US2 (staff tokens).

### Tests for User Story 3 (write first, must fail)

- [x] T054 [P] [US3] Write state-machine tests in `apps/leads/tests/test_domain.py`: every pair in `Stage × Stage` is allowed if and only if it appears in `TRANSITIONS` (new → contacted, lost; contacted → follow_up, enrolled, lost; follow_up → enrolled, lost; enrolled → exam, lost; exam → interview, lost; interview → admitted, lost; admitted → none; lost → follow_up)
- [x] T055 [P] [US3] Write `change_stage` service tests in `apps/leads/tests/test_services_stage.py`: an allowed move appends a `StageTransition` with `actor`, `actor_label` = `display_name`, `from_stage`, `to_stage`; `lead.stage == latest(transitions).to_stage` after every move; the first move out of `new` sets `first_contacted_at` only if null; `lost` without a reason raises a validation error "Indica el motivo de no conversión"; `lost` with `cost` stores it on the lead and the transition and clears `follow_up_at`; `admitted` clears `follow_up_at`; an empty `loss_reason` on other moves is treated as none; `lost → follow_up` clears `loss_reason`; disallowed moves raise `InvalidTransition` with "No se puede mover de «Nuevo» a «Inscrito»." and change nothing; `last_activity_at` updates; two concurrent moves on one lead (two threads/connections, `transaction=True`) are serialized and the second is validated against the first's result
- [x] T056 [P] [US3] Write selector tests in `apps/leads/tests/test_selectors.py`: `leads_for_cycle()` returns only the current cycle; `leads_for_cycle("2026-II")` returns that cycle; notes and transitions are ordered newest first; listing 50 leads with notes and transitions uses exactly 3 queries (`django_assert_num_queries`)
- [x] T057 [P] [US3] Write lead list and stage API tests in `apps/leads/tests/test_api_leads.py` (openapi-core validated): S3a array (not paginated), every `Lead` field from the contract present, `program: null` for "Por definir", `email: null` when absent, `first_response_hours` rounded to 1 decimal or null, `consent: {at, version}`, anonymized prospects show "Anonimizado" in personal fields; `?cycle=` filter; S3b `new → contacted` → 200 with the updated lead; S3c → 409 `invalid_transition`; S3d `lost` without reason → 400 then with `cost` → 200 and `follow_up_at` null; S3e reopen → 200 `loss_reason` null; S3f full walk to `admitted` then 409; unknown `id` → 404 `not_found`; no token → 401 `not_authenticated` on both endpoints; a `director` token works the same as `personal`; responses carry `Cache-Control: no-store`
- [x] T058 [P] [US3] Write quick-add API tests in `apps/intake/tests/test_api_quick_add.py`: S3g with a staff Bearer token and no Turnstile → 201; staff request with an explicit `consent: false` → 400 `details.consent`, and with `consent` omitted → 201; `created_via = staff`, `created_by` = the user, `consent_source = staff`, transition `actor_label` = staff name; `987111222@sin-correo.local` stored as `email = None`; missing `channel` or missing/invalid `phone` → 400 for staff; a match with an open lead → 201 with the existing `id` and a system note "Se volvió a registrar vía registro manual"; an expired or invalid Bearer token → 401 (not treated as anonymous)
- [x] T059 [P] [US3] Write `seed_demo_data` tests in `apps/leads/tests/test_seed_demo_data.py`: refuses with an error when `DEMO_DATA_ALLOWED` is false; creates `director@posgrado.demo` (Director) and `personal@posgrado.demo` (Personal UPG) with `DEMO_USER_PASSWORD`; creates about 60 leads spread across all stages whose history satisfies the stage invariant; running it twice does not duplicate anything
- [x] T060 [P] [US3] Write admin smoke tests in `apps/leads/tests/test_admin.py`: a superuser can open the lead changelist and change view; notes and transitions inlines are read-only; there are no add, delete or stage-change actions; a `Personal UPG` user cannot log in to `/gestion/`; a `Director` user (`is_staff=True`) can log in, list and edit programs and cycles and run "Marcar como proceso actual", but cannot open users or leads (FR-024, FR-013 role matrix)

### Implementation for User Story 3

- [x] T061 [US3] Implement `change_stage(public_id, to_stage, *, actor, loss_reason=None) -> Lead` in `apps/leads/services.py` per R7: `transaction.atomic()` + `select_for_update()`, validate against `TRANSITIONS`, require a `LossReason` for `lost` and drop it otherwise, append the `StageTransition`, set `first_contacted_at` on the first move out of `new`, clear `follow_up_at` on `admitted`/`lost`, set/clear `loss_reason`, touch `last_activity_at`; raise `InvalidTransition` with the Spanish stage labels
- [x] T062 [US3] Implement `leads_for_cycle(cycle_code=None) -> QuerySet` and `get_lead(public_id) -> Lead` (raises `Http404`, mapped to 404 `not_found`) in `apps/leads/selectors.py` with `select_related("prospect", "program")` and `Prefetch("notes", FollowUpNote.objects.order_by("-created_at", "-id"))` and `Prefetch("transitions", StageTransition.objects.order_by("-created_at", "-id"))` (3 queries total, R8)
- [x] T063 [US3] Implement `LeadSerializer`, `NoteSerializer`, `TransitionSerializer` and `ConsentSerializer` in `apps/leads/api/serializers.py`, shaped exactly as the contract `Lead` schema: `id` = `public_id`; names, `email` (`prospect.email_normalized`), `phone` (E.164), `program` code or null; `message` empty string when none; `first_response_hours = round((first_contacted_at − created_at) / 1 h, 1)` or null; `consent = {at, version}`; note `id` = the note's per-lead ordinal (window row number, oldest = 1), note `author` = `author_label`, `kind` = `note` for system notes; transition `actor` = `actor_label`; personal fields replaced by "Anonimizado" when `anonymized_at` is set
- [x] T064 [US3] Implement `LeadListView` (`GET /api/v1/leads/`, `pagination_class = None`, `?cycle=`) and `LeadStageView` (`POST /api/v1/leads/{id}/stage/`, body `StageChangeRequest`, calls `change_stage`, re-fetches with `get_lead` and returns `LeadSerializer`) in `apps/leads/api/views.py`, both using `IsStaffRole` and `StaffAPIView`; documented with `extend_schema`; routed in `apps/leads/api/urls.py` with the `PG-` path pattern from the contract
- [x] T065 [US3] Extend `RegistrationView` and `RegistrationSerializer` in `apps/intake/api/views.py` and `apps/intake/api/serializers.py` with the staff branch (R4): when `request.user` is an authenticated staff role, skip Turnstile, record the consent server-side with `consent_source = staff` (the staff path rejects only an explicit `consent: false`; an absent field is accepted), require `channel` and `phone`, map an email ending in `@` + `settings.PLACEHOLDER_EMAIL_DOMAIN` to `None`, apply `StaffRegistrationThrottle`, and call `register_lead(source=staff, actor=request.user)`
- [x] T066 [US3] Implement the management command `seed_demo_data` in `apps/leads/management/commands/seed_demo_data.py` per R17: refuse unless `settings.DEMO_DATA_ALLOWED`; create the two demo users through the User manager and add them to their groups, with `is_staff=True` for the Director (back-office catalog access, FR-024) and `is_staff=False` for Personal UPG; create about 60 leads with invented Peruvian names through `register_lead`: leads on the `facebook`, `instagram`, `linkedin`, `tiktok`, `web` and `referral` channels with `source=web_form` (actor label "Formulario web"), and `whatsapp` leads with `source=staff, actor=personal@posgrado.demo` (quick-add); never `import`, which belongs to feature 004; then walk them with `change_stage` following the frontend's mock stage distribution (notes and follow-up dates are added in T072, once `add_note` exists); idempotent via a marker check on the demo users
- [x] T067 [P] [US3] Register a read-only `LeadAdmin` in `apps/leads/admin.py` (superuser only; list display `public_id`, stage, program, channel, created_at; read-only `FollowUpNote` and `StageTransition` inlines; `has_add_permission`, `has_change_permission` for writes and `has_delete_permission` return False; Spanish `verbose_name`s) (R18)

**Checkpoint**: quickstart S3a–S3g pass; with seeded data the portal's dashboard, list, Kanban moves and detail history work.

---

## Phase 6: User Story 4 - Staff log interactions and schedule the next follow-up (Priority: P2)

**Goal**: `POST /api/v1/leads/{id}/notes/` and `PATCH /api/v1/leads/{id}/` (follow-up date), both returning the full lead; the first-contact rule.

**Independent Test**: quickstart S4.

**Depends on**: US3 (lead serializer, selectors, staff views).

### Tests for User Story 4 (write first, must fail)

- [X] T068 [P] [US4] Write `add_note` and `set_follow_up` service tests in `apps/leads/tests/test_services_notes.py`: a note is appended with `author`, `author_label` = `display_name`, trimmed body; `last_activity_at` updates; the first `whatsapp`/`call`/`email` note on a never-contacted lead sets `first_contacted_at`, a `note` (internal) or system note does not; a later contact note never moves `first_contacted_at`; body empty after trimming or > 2,000 characters raises a validation error; `set_follow_up` sets, changes and clears (`None`) the date and touches nothing else; a later move to `admitted`/`lost` clears it (cross-check with T055)
- [X] T069 [P] [US4] Write notes and PATCH API tests in `apps/leads/tests/test_api_notes.py` (openapi-core validated): S4 note → 201 with the updated lead and the note first in `notes`; empty body → 400 `validation_error` with `details.body`; unknown `kind` → 400; `PATCH {"follow_up_at": "2027-01-20T14:00:00Z"}` → 200 with it set; `{"follow_up_at": null}` → cleared; invalid datetime → 400; any other PATCH field is ignored or rejected per the contract; no PUT/DELETE on notes or transitions exists (405 or 404) (FR-028)

### Implementation for User Story 4

- [X] T070 [US4] Implement `add_note(public_id, kind, body, *, actor) -> Lead` and `set_follow_up(public_id, when, *, actor) -> Lead` in `apps/leads/services.py` per R10 (lock the lead row, append the note, apply the first-contact rule, touch `last_activity_at`); refactor `register_lead`'s `_add_system_note` to share the append path with `is_system = True`, `author = None`, `author_label = "Sistema"`
- [X] T071 [US4] Implement `LeadNotesView` (`POST /api/v1/leads/{id}/notes/`, body `NoteRequest`, returns 201 `LeadSerializer`) and `LeadDetailView` (`PATCH /api/v1/leads/{id}/`, body `FollowUpRequest`, returns 200 `LeadSerializer`) in `apps/leads/api/views.py`, using `IsStaffRole` and `StaffAPIView`, documented with `extend_schema`, routed in `apps/leads/api/urls.py`
- [X] T072 [US4] Complete `seed_demo_data` in `apps/leads/management/commands/seed_demo_data.py`: add notes of every kind through `add_note` and follow-up dates (some overdue) through `set_follow_up`; re-run T059

**Checkpoint**: quickstart S4 passes; the portal's "Registrar interacción" and "Fecha del próximo seguimiento" persist after reload.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Contract fidelity, security checks, end-to-end run, docs.

- [x] T073 Remove the `xfail` mark from `tests/contract/test_schema_includes_contract.py`, run it, and fix every drift between the generated schema and `specs/001-frontend-integration-api/contracts/openapi.yaml` (field names, enums, nullability, status codes) without changing the approved contract
- [x] T074 [P] Write `tests/contract/test_contract_sweep.py`: (a) SC-008: for every staff path and method in `contracts/openapi.yaml` (`GET /leads/`, `PATCH /leads/{id}/`, `POST /leads/{id}/stage/`, `POST /leads/{id}/notes/`), no token, a malformed token, an expired token and a deactivated user's token each get 401 `not_authenticated`, and a no-role user gets 403; (b) for one error case per endpoint (400, 401, 404, 409, 429), the body matches `ErrorEnvelope` and `request_id` equals `X-Request-ID` (S5)
- [x] T075 [P] Write `tests/contract/test_no_personal_data_in_logs.py`: run the S1–S4 flows with `caplog` at DEBUG for all loggers (including `django.request` on a 500) and assert no submitted name, email, phone or note body appears (FR-027, S5)
- [x] T076 [P] Write `tests/contract/test_performance.py`: create 1,000 leads with 3 notes and 3 transitions each and assert `GET /api/v1/leads/` uses exactly 3 data queries plus the auth user lookup (`django_assert_num_queries`) — this is the CI gate for SC-007. Timing checks (list < 2 s for SC-007, registration with the fake verifier < 1 s for SC-002) are marked `slow`, only emit a warning on CI runners, and are measured for real on the warm Docker stack during T079
- [x] T077 Run `python manage.py check --deploy` with `config.settings.production` and fix every warning (HSTS, secure cookies, SSL redirect, `SECRET_KEY` length) in `config/settings/production.py`
- [x] T078 Verify coverage ≥ 80% for every domain app under `apps/` (`core`, `accounts`, `catalog`, `leads`, `intake`) and add missing tests where it falls short
- [ ] T079 Run the end-to-end check with the frontend (quickstart §4, SC-001) against `docker compose` and record the result (screens checked, console errors: none, measured p95 for registration and list load time against SC-002 and SC-007) in `specs/001-frontend-integration-api/quickstart.md` under a "Validation log" heading — **Partial (2026-12-05)**: gates, S1–S5 (35/35) and the timings are recorded in the validation log. The frontend §4 run (screens, console) is still pending
- [x] T080 [P] Update the "Commands" section of `CLAUDE.md` and the setup section of `README.md` with the real setup, run, test, lint and seed commands from quickstart §1–§2
- [x] T081 [P] Add `invalid_credentials` to the error code list in `docs/architecture/api-guidelines.md` if not already present (R13)

---

## Dependencies & Execution Order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: depends on Setup. Blocks all user stories.
- **US1 (Phase 3)** and **US2 (Phase 4)**: both depend only on Foundational and can run in parallel.
- **US3 (Phase 5)**: depends on US1 (`register_lead`, registration view) and US2 (staff tokens, `IsStaffRole`).
- **US4 (Phase 6)**: depends on US3 (lead serializer, selectors, staff views).
- **Polish (Phase 7)**: depends on all stories.

```text
Setup → Foundational ─┬─ US1 ─┐
                      └─ US2 ─┴─ US3 ─ US4 ─ Polish
```

### Within each story

- Tests first; confirm they fail.
- Domain/normalization → services → selectors → serializers → views → URLs.
- Commit after each task or logical group (Conventional Commits).

### Key task dependencies

- T006 → T018 → T022 (Phase 1); T018 → T019–T021 (core app first); T022 → T023, T024, T029 (User before FKs); T025 → T026, T027, T029
- T028 → T029 → T030; T031 → T032
- T037, T038 → T039; T039, T040, T041, T042 → T043
- T048 → T049 → T051; T050 → T051
- T061, T062 → T063 → T064; T043 + T052 → T065; T061 → T066
- T070 → T071, T072

---

## Parallel Examples

### Foundational tests

```text
T011 apps/core/tests/test_exceptions.py
T012 apps/core/tests/test_request_id.py
T013 apps/core/tests/test_health.py
T014 apps/accounts/tests/test_services.py
T015 apps/catalog/tests/test_catalog.py
T016 apps/leads/tests/test_models.py
T017 tests/contract/test_schema_includes_contract.py
```

### User Story 1

```text
Tests:  T033 test_normalization.py | T034 test_services_register.py | T035 test_turnstile.py | T036 test_api_registration.py
Impl:   T037 normalization.py | T038 domain.generate_public_id | T040 turnstile.py | T041 throttles.py
```

### User Story 2 (alongside US1)

```text
Tests:  T045 test_api_token.py | T046 test_auth_enforcement.py | T047 test_cors.py
```

### User Story 3

```text
Tests:  T054 test_domain.py | T055 test_services_stage.py | T056 test_selectors.py | T057 test_api_leads.py
        T058 test_api_quick_add.py | T059 test_seed_demo_data.py | T060 test_admin.py
Impl:   T067 admin.py (alongside T061–T066)
```

### User Story 4

```text
Tests:  T068 test_services_notes.py | T069 test_api_notes.py
```

---

## Implementation Strategy

### MVP first (US1)

1. Phase 1 Setup → Phase 2 Foundational.
2. Phase 3 US1: the public form stores real registrations with consent, dedup and Turnstile.
3. **Stop and validate**: quickstart S1–S1g; the landing page works against the backend.

### Incremental delivery

1. Setup + Foundational → health, admin and Swagger up.
2. US1 → public registration (MVP).
3. US2 → staff sign-in (can be built at the same time as US1).
4. US3 → list, Kanban moves, quick-add, demo seed: the portal runs on real data.
5. US4 → notes and follow-up dates: the portal is fully functional (SC-001).
6. Polish → contract drift, logs, performance, `check --deploy`, end-to-end log.

### Two-developer split

- Developer A: Foundational `core` + `catalog` → US1 → US3.
- Developer B: Foundational `accounts` + `leads` models → US2 → US4 (after US3's serializer lands).

---

## Notes

- Out of scope here (tracked in [frontend-alignment.md](frontend-alignment.md) §6): architecture deck and diagram refactor, Figma check, constitution v1.1.0 approvals, `render.yaml` and the Render deployment (feature 005).
- Stage changes only through `leads.services.change_stage()`; no business logic in `save()` or signals (CLAUDE.md).
- Never log personal data; tests in T044 and T075 enforce it.
