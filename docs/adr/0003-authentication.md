# ADR-0003: Authentication: admin sessions, anonymous public API, JWT deferred

- **Status:** Superseded by [ADR-0010](0010-staff-api-jwt.md)
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

Staff use the Django admin (ADR-0002). The frontend repo only builds the public registration site,
which has no logged-in users. JWT was the preferred mechanism for staff calling the API from a
separate frontend, but no such client exists in the MVP.

## Decision

- **Staff** authenticate with **Django's session authentication** in the admin:
  - secure, HttpOnly cookies with `SameSite=Lax` and CSRF protection
  - strong password validators
  - session timeout of 8 hours
  - login attempt throttling
- The **public API** is **anonymous**. It is protected by Turnstile and throttling (ADR-0006),
  and only exposes registration and public catalogs.
- DRF's default permission is `IsAuthenticated`, so every public view must declare `AllowAny`
  explicitly. That makes public exposure an intentional choice.
- **JWT (djangorestframework-simplejwt) is deferred.** If a staff or Director client is added to
  the frontend, a new ADR will adopt simplejwt with short-lived access tokens (about 15 min) and
  rotating refresh tokens.

## Consequences

- There is no token infrastructure to build or secure in the MVP.
- Secure-by-default API permissions protect against accidentally exposing data.
- Adding a staff client later requires a new ADR and new endpoints. The services are already
  reusable.

## Alternatives considered

- **JWT now**: there is no consumer for it in the MVP (YAGNI).
- **Google sign-in with UNMSM accounts**: nice for staff, but depends on Google Workspace setup.
  Could be added later through django-allauth.
