# Architecture Decision Records

Short records of significant architecture decisions, in the [Michael Nygard format](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions).

- Copy [`template.md`](template.md) to `NNNN-short-title.md` with the next number.
- Statuses: `Proposed` → `Accepted` → (`Superseded by ADR-XXXX` | `Deprecated`).
- Accepted ADRs are never edited, except for status and links. Changing a decision means writing
  a new ADR that supersedes the old one.
- `/speckit-plan` MUST follow every `Accepted` ADR. A plan that needs to deviate from one proposes
  a new ADR.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-modular-monolith-django.md) | Modular monolith with Django, DRF and a service layer | Accepted |
| [0002](0002-django-admin-as-staff-ui.md) | Django admin as the staff CRM UI | Superseded by 0009 |
| [0003](0003-authentication.md) | Authentication: admin sessions, anonymous public API, JWT deferred | Superseded by 0010 |
| [0004](0004-hosting-gcp-cloud-run.md) | Hosting on Google Cloud Run + Cloud SQL, CI/CD with GitHub Actions | Superseded by 0011 |
| [0005](0005-scheduled-jobs-and-email.md) | Scheduled jobs with Cloud Scheduler + Cloud Run Jobs; email adapter; no Celery | Accepted (scheduling superseded by 0011) |
| [0006](0006-public-endpoint-protection.md) | Public endpoint protection with Cloudflare Turnstile + throttling | Accepted |
| [0007](0007-testing-strategy.md) | Testing strategy: pytest on PostgreSQL | Accepted |
| [0008](0008-python-tooling.md) | Python tooling: uv and ruff | Accepted |
| [0009](0009-frontend-staff-portal.md) | The frontend staff portal is the staff CRM UI | Accepted |
| [0010](0010-staff-api-jwt.md) | Staff API authentication with JWT (8-hour access token) | Accepted |
| [0011](0011-hosting-render.md) | Hosting on Render | Accepted |
| [0012](0012-public-admission-assistant.md) | Public admission assistant provider and data handling | Accepted |
| [0013](0013-spanish-field-names-for-frontend-owned-shapes.md) | Spanish field names where the frontend owns the response shape | Accepted |
| [0014](0014-free-demo-staging.md) | Free demo staging, with email through the Gmail API and no cron job | Proposed |
