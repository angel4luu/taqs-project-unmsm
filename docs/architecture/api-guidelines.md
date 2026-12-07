# API Guidelines

Status: **Baseline v1.1**, dated 2026-11-02 and updated 2026-11-30 (staff API and frontend contract, ADR-0009/0010).

Rules every REST endpoint in this repo MUST follow. The generated OpenAPI schema is the contract
with the frontend repo; these guidelines decide what that contract looks like.

The API has two audiences:

- **Public, anonymous** endpoints used by the registration site (catalogs, registration).
- **Staff** endpoints used by the frontend staff portal
  ([ADR-0009](../adr/0009-frontend-staff-portal.md)), authenticated with JWT Bearer tokens
  ([ADR-0010](../adr/0010-staff-api-jwt.md)).

Both follow every rule below.

---

## 1. Base URL and versioning

- All endpoints are under `/api/v1/`. The version is in the path, not in headers.
- **Non-breaking** changes (new optional request field, new response field, new endpoint) stay
  in `v1`. Clients MUST ignore unknown response fields.
- **Breaking** changes (removed or renamed field, changed type or meaning, a new required field)
  need `v2`, or explicit agreement with the frontend team recorded in the feature spec.
- Non-API endpoints:
  - `/health/live`: process is up (no DB access)
  - `/health/ready`: database is reachable
  - `/api/schema/`: OpenAPI 3 YAML
  - `/api/docs/`: Swagger UI (local and staging)
  - `/gestion/`: Django admin. It is not under the default `/admin/`, which reduces automated
    scanning.

## 2. Resources and naming

- Resources are **plural nouns in English**, kebab-case: `/api/v1/programs/`,
  `/api/v1/registrations/`.
- JSON fields are **snake_case** in English: `first_name`, `follow_up_at`.
- **The frontend's existing client is the reference contract** (constitution I). When it already
  defines a field name or code, the API uses it, even where these guidelines would have chosen
  differently. The current contract is in
  [frontend-alignment.md §3](../../specs/001-frontend-integration-api/frontend-alignment.md).
- Public identifiers are stable codes (`program` = `"mia"`, lead `id` = `"PG-7K3M9Q"`). Never
  expose auto-increment database IDs or internal UUIDs.
- Enums are sent as **lowercase snake_case codes** (`"follow_up"`, `"instagram"`). Endpoints that
  feed UI choices return `{ "code": "...", "label": "..." }`, with the label in Spanish.

**Documented exceptions: Spanish field names** ([ADR-0013](../adr/0013-spanish-field-names-for-frontend-owned-shapes.md)).
These endpoints use the frontend's own Spanish field names and values verbatim, because the
frontend reads their shapes directly, with no mapping layer. Error envelopes and error codes stay
in English on every endpoint.

| Endpoint | Feature | Spanish fields and values |
|---|---|---|
| `POST /api/v1/ia/chat/` | 006 | `respuesta`, `fuente` (`llm`, `faq`) |
| `GET /api/v1/ia/predictions/` | 002 | `pronostico`, `leads`, `probabilidad`, `nivel` (`alta`, `media`, `baja`, `postuló`, `cerrado`), `factores`… |
| `GET /api/v1/ia/model/` | 002 | the model card (`version`, `entrenado`, `datos`, `metricas`, `parametros`…) |
| `GET /api/v1/reports/overview/` | 002 | `historico`, `proyeccion` and their fields |

A new endpoint may join this list only if the frontend already reads its shape without
mapping, and only in the same pull request that adds it.

## 3. Methods and status codes

| Situation | Code |
|---|---|
| Successful read | `200 OK` |
| Resource created | `201 Created` |
| Accepted and processed with no body | `204 No Content` |
| Validation error | `400 Bad Request` |
| Not authenticated | `401 Unauthorized` |
| Authenticated but not allowed | `403 Forbidden` |
| Not found (also used to hide existence) | `404 Not Found` |
| Conflict with current state (for example a stale stage) | `409 Conflict` |
| Bot check failed | `400` with code `captcha_failed` |
| Throttled | `429 Too Many Requests` with a `Retry-After` header |
| Unexpected server error | `500` (generic message, details only in logs) |

## 4. Requests and responses

- `Content-Type: application/json; charset=utf-8`.
- Datetimes are **ISO 8601 in UTC with a `Z` suffix** (`2027-01-15T14:03:00Z`). Dates are
  `YYYY-MM-DD`. The frontend converts to America/Lima for display.
- Single resources are returned as the object itself, without a `data` wrapper.
- Lists use DRF `PageNumberPagination` with page size 20 (maximum 100). **Exception:**
  `GET /api/v1/leads/` returns a plain array of the selected cycle's leads, because the portal
  loads and filters the whole cycle in the browser (about 1,000 leads). Any new list follows the
  default:

```json
{
  "count": 42,
  "next": "https://.../api/v1/programs/?page=2",
  "previous": null,
  "results": [ { "code": "MSI-IA", "name": "Maestría en ..." } ]
}
```

- Filtering uses query params named after fields (`?degree=maestria&active=true`). Ordering uses
  `?ordering=name` or `?ordering=-created_at`.
- Responses to the public **must not leak internal state**. For example, the registration
  response is the same whether or not the person already existed.

## 5. Errors

Every error response, including DRF validation errors, uses this envelope. One custom
`EXCEPTION_HANDLER` in `apps/core` produces it.

```json
{
  "error": {
    "code": "validation_error",
    "message": "Algunos datos no son válidos.",
    "details": {
      "email": ["Ingresa un correo electrónico válido."],
      "consent_data_processing": ["Debes aceptar el tratamiento de datos personales."]
    },
    "request_id": "a1b2c3d4"
  }
}
```

- `code`: stable machine-readable string in English snake_case. Initial set: `validation_error`,
  `captcha_failed`, `invalid_credentials`, `throttled`, `not_found`, `not_authenticated`, `permission_denied`,
  `conflict`, `invalid_transition`, `server_error`.
- `message`: a human-readable sentence in **Spanish**, safe to show to users.
- `details`: field → list of messages. Use `non_field_errors` for errors not tied to a field.
  Omitted when empty.
- `request_id`: the same ID as in the logs and the `X-Request-ID` response header.
- Error responses never contain stack traces, SQL or personal data of other people.

## 6. Security

- HTTPS only in deployed environments, with HSTS.
- **CORS** allows only the frontend origins (per environment, from env vars, plus a regex limited
  to the team's Vercel previews), the methods `GET`, `POST`, `PATCH` and `OPTIONS`, the headers
  `Content-Type` and `Authorization`, and **no credentials** (tokens travel in the header, never
  in cookies).
- **Staff endpoints** require `Authorization: Bearer <access>`. Access tokens last 8 hours, with no
  refresh in the demo-data MVP ([ADR-0010](../adr/0010-staff-api-jwt.md)). A `401` makes the portal
  return to its login page. Login
  (`POST /api/v1/auth/token/`) is throttled per IP and per account. Role checks
  (`personal`, `director`) happen in permissions **and** in services.
- **Staff responses** may contain personal data, so they are never cached
  (`Cache-Control: no-store`).
- **Public write endpoints** (for example `POST /registrations/`) MUST:
  - require a Turnstile token (`turnstile_token`) verified server-side
    ([ADR-0006](../adr/0006-public-endpoint-protection.md))
  - be throttled per IP (initially `10/hour` and `3/minute`, tunable through env vars)
  - validate and limit input sizes (names ≤ 100 chars, request body ≤ 10 KB)
- The public **chat** endpoint (feature 006) is throttled per IP (an initial limit is set in 006's plan), its messages are never logged, and it never receives lead data.
- Public read endpoints (catalogs) are throttled more generously (`120/minute`) and may be cached
  (`Cache-Control: public, max-age=300`).
- Never log request bodies of public endpoints, since they contain personal data.

## 7. Documentation (OpenAPI)

- drf-spectacular generates the schema from code. Every view MUST have `@extend_schema` with:
  summary, request/response serializers, error responses (using the error-envelope schema),
  and examples for the main success and failure cases.
- CI runs `manage.py spectacular --validate --fail-on-warn`, so a warning fails the build.
- Each feature plan exports its contracts to `specs/NNN-*/contracts/openapi.yaml`. The frontend
  team reviews contract changes before implementation starts.

## 8. MVP endpoints (outline)

The exact shapes are in
[frontend-alignment.md §3](../../specs/001-frontend-integration-api/frontend-alignment.md) and in
each feature's `contracts/openapi.yaml`.

| Method | Path | Auth | Purpose | Feature |
|---|---|---|---|---|
| POST | `/api/v1/registrations/` | public + Turnstile, or staff token (quick-add) | Register interest → `{id, message}` | 001 |
| POST | `/api/v1/auth/token/` | public, throttled | Staff login → `{access, name, role}` | 001 |
| GET | `/api/v1/leads/` | staff | Current cycle's leads with notes and transitions (`?cycle=`) | 001 |
| POST | `/api/v1/leads/{id}/stage/` | staff | Change stage → lead | 001 |
| POST | `/api/v1/leads/{id}/notes/` | staff | Add a note → lead | 001 |
| PATCH | `/api/v1/leads/{id}/` | staff | Set `follow_up_at` → lead | 001 |
| GET | `/api/v1/ia/predictions/` | staff | Application probability for every current-cycle lead, plus a cycle forecast | 002 |
| GET | `/api/v1/ia/model/` | staff | Model card: metrics, ROC, comparison, coefficients | 002 |
| GET | `/api/v1/reports/overview/` | staff | Per-cycle history and current-cycle projection | 002 |
| POST | `/api/v1/ia/chat/` | public, throttled | Admission assistant (language model with FAQ fallback, ADR-0012) | 006 |

Public catalog endpoints (`/programs/`, `/admission-cycles/current/`, `/channels/`) are deferred
until the frontend consumes them.

Example `POST /api/v1/registrations/` request (the frontend's `registroAApi`, plus the Turnstile
token). `program` may be `"orientacion"` ("Por definir"):

```json
{
  "first_name": "María",
  "last_name": "Quispe",
  "email": "maria@example.com",
  "phone": "987654321",
  "program": "mia",
  "channel": "instagram",
  "preferred_contact": "whatsapp",
  "message": "¿Tienen horarios de fin de semana?",
  "consent": true,
  "promo_opt_in": false,
  "turnstile_token": "..."
}
```

Response `201` (same shape for new and duplicate registrations):

```json
{
  "id": "PG-7K3M9Q",
  "message": "¡Gracias! Hemos recibido tu registro. Te enviaremos la información a tu correo."
}
```
