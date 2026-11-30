# ADR-0004: Hosting on Google Cloud Run + Cloud SQL, CI/CD with GitHub Actions

- **Status:** Superseded by [ADR-0011](0011-hosting-render.md)
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

The FISI datacenter is not available, so the strategic proposal targets Google Cloud. Load is low
and bursty (after ad campaigns), the budget is minimal, and the team has little operations time.
The code is on GitHub.

## Decision

- **Environments in the MVP:**
  - **local** (Docker Compose: `web`, `db`, `mailpit`) during all sprints, used by backend and
    frontend developers
  - a single **GCP staging** environment with **demo data only**, deployed once at the end of the
    MVP (feature 008)
  - **production is out of MVP scope**
- **Compute:** Cloud Run (container) for the `web` service, with min instances = 0. Cloud Run jobs
  run `migrate` and the scheduled commands with the same image.
- **Database:** Cloud SQL for PostgreSQL 16, shared-core tier, automated daily backups. Connections
  go through the built-in Cloud SQL connector (unix socket).
- **Region:** `southamerica-west1`.
- **Secrets:** Secret Manager, exposed to Cloud Run as env vars.
- **Images:** Artifact Registry.
- **Static files:** WhiteNoise. No object storage in the MVP.
- **CI (GitHub Actions, from feature 001):** on every PR, run lint, tests on PostgreSQL, the
  migrations check, the schema check and `check --deploy`.
- **CD (from feature 008):** on merge to `main`, build, push, run the `migrate` job, deploy to
  staging and smoke test. GitHub authenticates to GCP with Workload Identity Federation, so there
  are no service account keys.
- **Frontend:** the public site (Next.js) is hosted on **Vercel** by the frontend team. This
  backend only allows its origins in CORS: the production URL, plus a regex for the team's
  preview deployments.

## Consequences

- No servers to manage, scale-to-zero, and no cloud cost during the sprints.
- Cloud problems surface late. This is mitigated by a production-like Docker setup, `check
  --deploy` in CI, and a deploy rehearsal on day 1 of Sprint 3.
- Staging MUST NOT hold real prospect data. Real use requires a future production ADR and feature
  (PITR, alerting, a real email domain, a retention process).
- Cold starts of about 1–3 s can happen, which is acceptable for a demo environment.

## Alternatives considered

- **Compute Engine VM**: cheaper per hour, but the team would have to patch, secure and back it up.
- **App Engine Standard**: works, but Cloud Run is more portable (any container) and is Google's
  current recommendation.
- **Cloud Build instead of GitHub Actions**: would only make sense if the repo were not on GitHub.
