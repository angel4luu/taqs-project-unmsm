# ADR-0005: Scheduled jobs with Cloud Scheduler + Cloud Run Jobs; email adapter; no Celery

- **Status:** Accepted (scheduling via Cloud Scheduler + Cloud Run jobs superseded by [ADR-0011](0011-hosting-render.md))
- **Date:** 2026-11-02
- **Deciders:** Group 9

## Context

The MVP needs two things. First, a confirmation email to prospects after registration. Second, a
daily reminder digest to staff about stale leads. Volume is tiny: tens of emails per day.

## Decision

- **Email adapter:** `notifications` exposes `send_email(template, to, context, lead=None)`. It
  uses Django's email backend (SMTP or a provider's backend, configured through env), so the
  provider can change without code changes. Locally, mail goes to Mailpit; in tests, Django's
  locmem backend is used.
- There is **no email log table**. A successful confirmation sets `Lead.confirmation_sent_at`.
  Failures are written to the structured logs with the lead ID only (no personal data).
- **Confirmation email:** sent synchronously with a short timeout inside
  `transaction.on_commit`, after registration. A failure leaves `confirmation_sent_at` empty and
  never affects the API response.
- **Scheduled work:** Django **management commands** run as **Cloud Run jobs**, triggered by
  **Cloud Scheduler** (timezone America/Lima):
  - `send_followup_reminders`: daily at 08:00, Mon–Sat. Idempotent per day.
  - `retry_failed_emails`: every 15 minutes. It resends confirmations for web-form leads where
    `confirmation_sent_at` is empty and that were created in the last 24 hours.
- **No Celery, Redis or message broker.**
- **Locally**, email goes to the `mailpit` container and developers run the commands by hand.
  Cloud Scheduler is configured only in GCP staging (feature 008).

## Consequences

- Minimal infrastructure. Jobs are plain commands that are easy to test and run by hand.
- A registration request waits for the email send (bounded by a timeout of about 5 s). This is
  acceptable at this volume.
- If async needs grow (for example WhatsApp messaging), we revisit this with Cloud Tasks before
  considering Celery.
- The provider is still open (OQ-1 in overview.md). The adapter keeps that decision cheap.

## Alternatives considered

- **Celery + Redis (Memorystore)**: adds cost and operations work for a few emails a day.
- **Cloud Tasks for each email**: more robust but more moving parts. The `retry_failed_emails`
  job is enough.
