# ADR-0014: Free demo staging, with email through the Gmail API and no cron job

- **Status:** Proposed
- **Date:** 2026-12-07
- **Deciders:** Group 9
- **Amends:** [ADR-0011](0011-hosting-render.md) (the cron job and how staging sends email). The
  email adapter of [ADR-0005](0005-scheduled-jobs-and-email.md) is kept: the new transport is a
  Django email backend.

## Context

Feature 005 deploys staging for a demo and a training session that last a few days. The team
decided (2026-12-07) that staging must cost nothing, that confirmation emails must arrive at
once, and that adding code is fine. Render's documentation (read 2026-12-07) says:

- Free web services block outbound SMTP (ports 25, 465 and 587). HTTPS (443) is not blocked.
- Cron jobs have no free plan.
- Free web services have no shell and no pre-deploy command, and spin down after 15 minutes.

The team already has a Gmail account used in feature 003's validation. Gmail can send through
its HTTPS API (`users.messages.send`) with an OAuth 2.0 refresh token, at no cost.

## Decision

For the MVP staging environment:

- **Email through the Gmail API.** A new Django email backend,
  `apps.notifications.backends.GmailAPIBackend`, sends each message as a raw MIME message to
  `https://gmail.googleapis.com/gmail/v1/users/me/messages/send`, after exchanging a refresh
  token for an access token at `https://oauth2.googleapis.com/token`. It uses only the standard
  library (`urllib`), honours `EMAIL_TIMEOUT`, and raises `OSError` subclasses on failure, which
  feature 003 already treats as a send failure. Staging selects it with `EMAIL_BACKEND`; the
  client ID, client secret and refresh token are Render secrets. The sender is the team's Gmail
  address. The allow-list (`EMAIL_ALLOWED_RECIPIENTS`) stays mandatory.
- **No cron job.** The confirmation goes out right after registration, as feature 003 designed.
  The digest and any retries run by hand from a team machine with
  `python manage.py run_scheduled_jobs [--digest-now]` against staging's external database URL,
  which is how feature 003 defines its own validation ("running the scheduler by hand").
- **Bot check bypass for the demo.** The deployed frontend has no Turnstile widget yet, so
  staging sets `TURNSTILE_DEMO_BYPASS=true`. It only takes effect when `DEMO_ENVIRONMENT=true`,
  shows as `core.I001` at start-up, and `core.W011` refuses it anywhere else. Throttling stays.
  Recorded as an accepted exception (security checklist C11); removed once the widget ships.
- Everything else in ADR-0011 stands: free Docker web service, free PostgreSQL 16, `virginia`,
  migrations at container start, deploy after CI checks pass.

## Consequences

- Staging costs $0. Confirmations arrive within seconds.
- One-off setup in Google Cloud (free): a project, the Gmail API enabled, an OAuth consent screen
  with the team account as test user, an OAuth client, and a refresh token obtained once (OAuth
  2.0 Playground). Documented in the runbook.
- While the consent screen is in "Testing" status, Google expires the refresh token after
  **7 days**. That covers a few days of demo; the runbook says how to get a new token. Publishing
  the app would need Google's verification for the `gmail.send` scope, which the demo does not
  need.
- Gmail's own sending limits (hundreds per day) are far above demo volume.
- Without a cron job nothing retries a failed confirmation automatically; a manual scheduler
  run sends it within its 24-hour window.
- New code to test and keep: one backend of about 60 lines, unit-tested with the HTTP calls
  mocked. Local development keeps Mailpit over SMTP.
- Render's free plan notes that services may be suspended for high outbound API traffic; demo
  traffic is a handful of calls.

## Alternatives considered

- **Smallest paid web plan + Gmail SMTP**: no code, about $2 a week; rejected, must be free.
- **Cron job sending email**: cron jobs are not free.
- **Transactional providers over HTTPS (Brevo, Resend)**: free tiers and similar code, but a new
  external account and sender verification; Gmail is already the team's account.
- **No email on staging**: free and no code, but confirmations could not be shown on staging.
- **A free external scheduler (for example a GitHub Actions schedule)**: would need the database
  URL and Gmail secrets in GitHub; a manual run is enough for a few days.
