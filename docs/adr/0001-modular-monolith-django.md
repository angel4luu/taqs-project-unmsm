# ADR-0001: Modular monolith with Django, DRF and a service layer

- **Status:** Accepted
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

The strategic proposal fixes Django + PostgreSQL. The team has 5 developers, 6 weeks, low load
(about 2,000 leads per year) and must hand the system over to FISI IT. The domain is small but has
real rules (funnel transitions, deduplication, consent) that must not be bypassed by the admin,
the API or import scripts.

## Decision

We will build **one Django 5.2 LTS project** deployed as a single service, split into Django apps
by domain area (`core`, `accounts`, `catalog`, `leads`, `intake`, `notifications`, `reporting`).
The public API uses **Django REST Framework**.

Inside each app:
- `models.py`: data and simple invariants only.
- `services.py`: every write and business rule (for example `register_lead`, `change_stage`).
  Services are plain functions with explicit arguments that run inside `transaction.atomic`.
- `selectors.py`: read queries used by the admin, the API and reports.
- `api/` (serializers and views) and `admin.py`: thin adapters that call services and selectors.

Apps follow the dependency rules in [overview.md §6](../architecture/overview.md#6-building-blocks-django-apps).

## Consequences

- The admin, the API, management commands and tests all use the same business rules.
- One deployable unit keeps CI/CD and operations simple.
- Developers must resist putting logic in `save()`, signals or admin actions. Code review checks
  this.
- If a staff SPA is built later, it reuses the services without changing them.

## Alternatives considered

- **Microservices**: unjustified for this load and team size, and would add operational cost.
- **Fat models / logic in views and serializers**: faster at first, but the admin and API would
  end up with duplicated, diverging rules.
- **FastAPI**: a good API framework, but has no built-in admin, which ADR-0002 depends on, and the
  team was given Django.
