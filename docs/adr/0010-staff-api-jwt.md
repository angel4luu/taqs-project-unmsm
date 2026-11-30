# ADR-0010: Staff API authentication with JWT (8-hour access token)

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Group 9
- **Supersedes:** [ADR-0003](0003-authentication.md)

## Context

ADR-0003 deferred JWT until the frontend had a staff client. With
[ADR-0009](0009-frontend-staff-portal.md), it has one. The portal is a static Next.js export on
Vercel that calls the API on another origin. Its client (`src/lib/services/repositorio.ts`)
already does three things:

- calls `POST /api/v1/auth/token/` with `{username, password}` and reads `{access, name, role}`
- stores the token in `sessionStorage` and sends it as `Authorization: Bearer`
- on `401`, clears the session and redirects to `/portal/login/`, with the comment "el token dura
  8 h"

It has no refresh flow. The guiding decision for feature 001 is that the frontend changes as
little as possible.

## Decision

- Staff API authentication uses **djangorestframework-simplejwt**, with **access tokens only**:
  - `POST /api/v1/auth/token/`: `{username, password}`, where `username` carries the staff
    email. Returns `{access, name, role}`, with `role` being `personal` or `director`.
  - Access token lifetime: **8 hours** (one working shift). No refresh endpoint in the MVP.
  - Every request re-checks that the user is still active, so deactivating an account takes
    effect immediately.
- Tokens travel only in the `Authorization` header. CORS allows the frontend origins and that
  header, **without credentials or cookies**, so the API has no CSRF exposure.
- Login is throttled per IP and per account. Failures return one generic Spanish message.
- Roles come from the Django groups `Personal UPG` and `Director`. Superusers are reported as
  `director`.
- The **Django admin keeps session authentication**, unchanged from ADR-0003: secure, HttpOnly,
  SameSite=Lax cookies, CSRF, and an 8-hour session.
- The **public API stays anonymous**, protected by Turnstile and throttling (ADR-0006). DRF's
  default permission stays `IsAuthenticated`, so public views must declare `AllowAny`.

## Consequences

- The frontend needs no changes for login, and there is one new dependency (simplejwt).
- A leaked token is usable for up to 8 hours, and tokens in `sessionStorage` can be stolen
  through XSS. This is accepted **only because the MVP environment holds demo data**. Before any
  production use, a new ADR must add one of:
  - short-lived access tokens plus rotating refresh tokens
  - a backend-for-frontend with HttpOnly cookies

## Alternatives considered

- **15-minute access plus rotating refresh tokens**: safer, but needs a refresh flow in the
  frontend. Deferred to production hardening.
- **Session cookies across origins**: needs `SameSite=None` cookies, CSRF handling across domains
  and credentialed CORS. That is fragile with Vercel previews.
- **Google sign-in with UNMSM accounts**: depends on a Workspace setup that nobody has confirmed.
