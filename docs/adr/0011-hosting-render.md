# ADR-0011: Hosting on Render

- **Status:** Accepted
- **Date:** 2026-11-30
- **Deciders:** Group 9
- **Supersedes:** [ADR-0004](0004-hosting-gcp-cloud-run.md), and the scheduling part of
  [ADR-0005](0005-scheduled-jobs-and-email.md) (Cloud Scheduler + Cloud Run jobs)

## Context

The frontend team's repo is configured for a backend on **Render**: its README sets
`NEXT_PUBLIC_API_URL=https://posgrado-fisi-api.onrender.com`. ADR-0004 chose Google Cloud Run +
Cloud SQL. Feature 001 aims to change the frontend as little as possible, and the team wants one
hosting story.

The MVP still ends with a single environment that holds **demo data only**. Render's own
documentation (checked 2026-11-30) says:

- **Docker** web services are supported, and a **Blueprint** (`render.yaml`) declares web
  services, cron jobs, Postgres databases and environment groups as code.
- **Free web services** spin down after 15 minutes without traffic and take about one minute to
  wake. They get 750 instance hours per month and may be restarted at any time.
- **Free Postgres** expires 30 days after creation (14 days' grace), holds 1 GB, and has **no
  backups**. Only one free database is allowed per workspace. Major versions 13–18 are available.
- The **pre-deploy command** exists only for paid services.
- **Cron jobs** have no free tier. They are billed by the second, with a minimum of $1 per month
  per cron job service.
- **Regions**: Oregon, Ohio, Virginia, Frankfurt, Singapore. There is no South American region,
  and a service's region cannot be changed later.

## Decision

- **Platform:** Render, declared in a Blueprint `render.yaml` at the repo root:
  - **Web service** `crm-backend-stg`: `runtime: docker`, built from the same Dockerfile used
    locally (gunicorn, WhiteNoise). Health check path `/health/ready`.
  - **Render Postgres** `crm-stg`, **PostgreSQL 16** (the same major version as local and CI).
  - **One cron job** `crm-scheduler`, from the same image. It runs every 15 minutes, calls
    `manage.py run_scheduled_jobs`, retries confirmation emails, and sends the daily reminder
    digest once its 08:00 America/Lima slot has passed. Both tasks are idempotent. Using one cron
    service keeps the cost at one $1-minimum service instead of two.
  - An **environment group** holds the shared settings. Secrets (`DJANGO_SECRET_KEY`, JWT
    signing key, Turnstile secret, email credentials) are set as Render secret environment
    variables and are never committed. The Blueprint marks them `sync: false`.
- **Region:** `virginia`. All services and the database go in the same region. Render has no
  South American region, and Virginia is the closest of the available ones.
- **Plans:**
  - The web service starts on the **free** plan. Spin-down is accepted for the demo, and the
    frontend's loading states cover the cold start. It moves to the smallest paid plan
    (`0.5c-512mb`) if cold starts hurt the final demo.
  - The database starts on the **free** plan for the deploy rehearsal. It moves to the smallest
    paid plan (`0.1c-256mb`) if the demo period would pass the 30-day expiry, or if backups are
    needed.
- **Migrations:** because the free plan has no pre-deploy command, the container start command
  runs `manage.py migrate --noinput` before starting gunicorn. On a paid plan this moves to the
  pre-deploy command.
- **CI/CD:** GitHub Actions runs CI on every PR (unchanged). Render auto-deploys `main` after CI
  passes (the "deploy after checks pass" setting). No cloud credentials are stored in GitHub.
- **Data residency:** the environment holds **demo data only**. Real prospects' data hosted in the
  USA is a cross-border transfer under Ley 29733. The production feature must address it
  (consent text, or a different host) before any real use.

## Consequences

- Infrastructure as code in one file, and no IAM, Workload Identity or registry setup. The
  deploy rehearsal is much simpler than on GCP.
- The first request after idle time takes about a minute, so latency targets apply to a warm
  service only.
- A free database must be recreated (and reseeded with `seed_demo_data`) every 30 days, unless it
  is upgraded.
- Cost: at least $1 per month for the cron job, plus any upgrades.
- `NUM_PROXIES` (ADR-0006) is set for Render's proxy, so throttling sees the real client IP.
- Logs and metrics come from Render's dashboard. The JSON logs with request IDs stay the same.
- ADR-0005's email adapter, no-Celery rule and job commands are unchanged. Only the trigger
  mechanism moves from Cloud Scheduler to a Render cron job.

## Alternatives considered

- **Google Cloud Run + Cloud SQL (ADR-0004)**: scales to zero and has a closer region
  (`southamerica-west1`), but needs more setup and differs from what the frontend team
  configured.
- **Fly.io / Railway**: similar developer experience, but nobody on the team has chosen them and
  the frontend does not point to them.
