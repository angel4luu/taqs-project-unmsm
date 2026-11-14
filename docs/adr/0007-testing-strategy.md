# ADR-0007: Testing strategy: pytest on PostgreSQL

- **Status:** Accepted
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

Constitution principle III requires test-first development for domain rules and contract tests
for every endpoint. Behaviour that depends on PostgreSQL (`select_for_update`, constraints, case
handling) must be exercised in tests.

## Decision

- **pytest + pytest-django + pytest-cov + factory_boy.** Tests live in `apps/<app>/tests/`.
- Tests always run against **PostgreSQL** (Docker Compose locally, a service container in CI).
  SQLite is never used.
- Test layers:
  - **Unit / service**: state machine, deduplication, normalization, indicators, permissions.
    Written test-first.
  - **API contract**: every endpoint, covering success, validation errors, captcha or throttle
    failures, and the error envelope shape. Responses are checked against the OpenAPI schema.
  - **Admin**: smoke tests that the main admin pages and custom views render and that their
    actions call services (Django test client).
  - **Commands**: reminder digest and Excel import (dry run and real run) with fixtures.
- External services (Turnstile, email) are replaced with fakes. No test hits the network.
- CI gate: all tests pass, and coverage of `apps/leads`, `apps/intake`, `apps/reporting` and
  `apps/notifications` is ≥ 80%.

## Consequences

- Slightly slower than SQLite, but the tests are trustworthy.
- Factories give consistent test data and readable tests.

## Alternatives considered

- **Django's unittest runner**: more verbose. pytest fixtures and plugins fit better.
- **SQLite for speed**: hides PostgreSQL-specific behaviour.
