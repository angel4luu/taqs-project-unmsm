# API Guidelines

Status: **Baseline v1 (proposed)**, dated 2026-11-02.

Rules every REST endpoint in this repo MUST follow. The generated OpenAPI schema is the contract
with the frontend repo; these guidelines decide what that contract looks like.

In the MVP the API is **public and anonymous** (used by the registration site). Staff work in the
Django admin ([ADR-0002](../adr/0002-django-admin-as-staff-ui.md)). If staff endpoints are added
later, they MUST follow the same rules plus [ADR-0003](../adr/0003-authentication.md).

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
- JSON fields are **snake_case** in English: `first_name`, `program_code`.
- Public identifiers: UUIDs or stable codes (`program.code`, `lead.public_reference`). Never
  expose auto-increment database IDs.
- Enums are sent as **codes** (`"FACEBOOK"`). Endpoints that feed UI choices return
  `{ "code": "...", "label": "..." }`, with the label in Spanish.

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
- Lists use DRF `PageNumberPagination` with page size 20 (maximum 100):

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
  `captcha_failed`, `throttled`, `not_found`, `not_authenticated`, `permission_denied`,
  `conflict`, `invalid_transition`, `server_error`.
- `message`: a human-readable sentence in **Spanish**, safe to show to users.
- `details`: field → list of messages. Use `non_field_errors` for errors not tied to a field.
  Omitted when empty.
- `request_id`: the same ID as in the logs and the `X-Request-ID` response header.
- Error responses never contain stack traces, SQL or personal data of other people.

## 6. Security

- HTTPS only in deployed environments, with HSTS.
- **CORS** allows only the public site origins (per environment, from env vars), the methods
  `GET`, `POST` and `OPTIONS`, and no credentials.
- **Public write endpoints** (for example `POST /registrations/`) MUST:
  - require a Turnstile token (`turnstile_token`) verified server-side
    ([ADR-0006](../adr/0006-public-endpoint-protection.md))
  - be throttled per IP (initially `10/hour` and `3/minute`, tunable through env vars)
  - validate and limit input sizes (names ≤ 100 chars, request body ≤ 10 KB)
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

## 8. Initial public endpoints (MVP outline)

Detailed contracts are defined in the feature plans; this list only fixes names and intent.

| Method | Path | Purpose | Feature |
|---|---|---|---|
| GET | `/api/v1/programs/` | Active programs for the form (code, name, degree, brochure URL) | 002 |
| GET | `/api/v1/admission-cycles/current/` | Current cycle and its registration dates | 002 |
| GET | `/api/v1/channels/` | "¿Cómo te enteraste?" options | 003 |
| POST | `/api/v1/registrations/` | Register interest (prospect + lead + consent) | 003 |

Example `POST /api/v1/registrations/` request (illustrative; the final contract is decided in
feature 003):

```json
{
  "first_name": "María",
  "last_name": "Quispe",
  "email": "maria@example.com",
  "phone": "+51987654321",
  "program_code": "MSI-IA",
  "channel": "INSTAGRAM",
  "utm": { "source": "instagram", "medium": "paid", "campaign": "2027-I-ia" },
  "consent_data_processing": true,
  "consent_promotional": false,
  "consent_text_version": "2026-11-v1",
  "turnstile_token": "..."
}
```

Response `201`:

```json
{
  "reference": "PG-2027I-000123",
  "message": "¡Gracias! Hemos recibido tu registro. Te enviaremos la información a tu correo."
}
```
