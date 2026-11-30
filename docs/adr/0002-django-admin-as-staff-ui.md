# ADR-0002: Django admin as the staff CRM UI

- **Status:** Superseded by [ADR-0009](0009-frontend-staff-portal.md)
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

UPG staff need a CRM: a lead list, a Kanban board by funnel stage, a lead detail page with notes
and history, and Director reports. The frontend repo has limited capacity in 6 weeks and must
deliver the public registration site. The strategic proposal already mentions a "Panel
administrativo en Django".

## Decision

We will build the **staff UI with the Django admin**, served by this backend at `/gestion/`:

- Standard `ModelAdmin`s for lists, search, filters and catalogs. Labels are in Spanish.
- **Custom admin views** (registered through `AdminSite.get_urls`) for the Kanban board and the
  Director reports. They use Django templates that extend the admin's base template.
- Stage changes, notes and manual entry go through admin forms and actions that **only call
  services** (ADR-0001). History and notes are read-only inlines, so they cannot be edited.
- Interactivity is kept minimal. Drag-and-drop on the Kanban is optional; if added, it uses a
  small JS library and posts to an admin view that calls `change_stage`.

The frontend repo builds only the **public registration site**.

## Consequences

- The fastest way to get a usable, secure staff UI (login, permissions, CSRF, lists).
- This backend now renders HTML for staff. The constitution was amended so that principle I
  allows this, limited to the admin.
- The UX is functional but not polished, so training covers it.
- Customizing the admin heavily can get messy. Custom pages are limited to the Kanban board and
  the reports.

## Alternatives considered

- **Staff SPA in the frontend repo**: better UX, but needs the JWT staff API and doubles frontend
  work. Deferred.
- **Third-party admin themes (Unfold, Jazzmin)**: may improve look and feel; can be evaluated
  later as a new dependency with justification.
