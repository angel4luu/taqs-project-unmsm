# ADR-0009: The frontend staff portal is the staff CRM UI

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Group 9
- **Supersedes:** [ADR-0002](0002-django-admin-as-staff-ui.md)

## Context

ADR-0002 put the staff CRM (lead list, Kanban, notes, reports) in the Django admin, because the
frontend team was only expected to build the public registration site.

The frontend team shipped more than that. The deployed site (`posgrado-fisi-crm.vercel.app`)
includes a complete staff portal at `/portal/`:

- login with roles
- dashboard
- prospect list with search and filters
- Kanban with drag and drop
- prospect detail with interactions, history and next follow-up date

It runs on mock browser data and already contains an HTTP client for `/api/v1/` with Bearer
tokens. The review is recorded in
[`specs/001-frontend-integration-api/frontend-alignment.md`](../../specs/001-frontend-integration-api/frontend-alignment.md).

## Decision

- The **Next.js staff portal** in the frontend repo is the staff UI for UPG staff and the
  Director.
- This backend exposes an **authenticated staff REST API** under `/api/v1/` that follows the
  contract the portal's client already speaks (`src/lib/services/mapeo.ts`):
  - the current cycle's leads, with notes and history
  - stage changes, notes, follow-up date
  - quick-add through the registration endpoint with a staff token

  AI and analytics endpoints follow in feature 002.
- The **Django admin** (`/gestion/`) is kept, but only for:
  - superusers (TI): users, data fixes through services, Excel import, anonymization
  - the Director: catalogs (programs, admission cycles)

  The custom Kanban and report admin pages planned in ADR-0002 are **not** built.
- Business rules stay in services (ADR-0001). The API and the admin call the same services.

## Consequences

- Staff get the UI the frontend team designed (Figma) and already built, which is better than
  the admin.
- The backend now owns a larger API surface, and every endpoint needs contract tests
  (constitution III).
- It requires staff authentication for the API ([ADR-0010](0010-staff-api-jwt.md)) and stricter
  CORS for authenticated calls.
- The portal computes its dashboard in the browser from the full lead list. Server-side,
  tested indicators arrive with the reports in feature 002.
- The frontend already has its API client and mapping layer. Its only required change is the
  Turnstile widget (alignment register §5).

## Alternatives considered

- **Keep the Django admin (ADR-0002)**: throws away a finished, deployed portal and leaves two
  staff UIs competing.
- **Both portal and admin Kanban/reports**: doubles the UI work in a 6-week window
  (constitution V).
