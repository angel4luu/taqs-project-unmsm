# Quickstart: validate the MVP staging release (005)

Contracts: [render-blueprint.md](contracts/render-blueprint.md),
[deploy-checks.md](contracts/deploy-checks.md), [gmail-api-backend.md](contracts/gmail-api-backend.md),
[smoke-test.md](contracts/smoke-test.md),
[security-checklist.md](contracts/security-checklist.md). Full procedures:
`docs/operations/staging-runbook.md`. Staging is free: one web service and one database, no cron
job; email goes through the Gmail API over HTTPS (ADR-0014, proposed).

## L. Local checks before the rehearsal

```bash
docker compose exec web uv run pytest apps/core apps/notifications   # checks, banner, hosts, Gmail backend
render blueprints validate render.yaml                    # Render CLI 2.7+
# Simulate Render's start-up refusal: no Turnstile secret → the start command must stop.
docker compose run --rm -e RENDER=true -e DJANGO_SETTINGS_MODULE=config.settings.production \
  -e DJANGO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(50))')" \
  web sh bin/start-web.sh; echo "exit $?"
```

Expected: tests pass; the blueprint validates; the start command prints `core.W001` (and other
warnings for unset values, including `core.W009` for the console email default) and exits
non-zero before migrating. Open http://localhost:8000/gestion/ with `DEMO_ENVIRONMENT=true` and
see the "Entorno de demostración" banner.

## S1. Deploy rehearsal (US1)

0. Google Cloud (free), as the team Gmail account: create the OAuth client and refresh token
   ([gmail-api-backend.md](contracts/gmail-api-backend.md) §One-off setup).
1. Render dashboard → New → Blueprint → this repo, branch `main`. Enter every `sync: false`
   value (runbook, "Secrets"). Expected: one free web service and one free database, nothing
   billable.
2. Wait for the web service to turn "Live". `curl -s $API/health/ready` → 200.
3. On a team machine, with the staging values in an uncommitted env file in the scratch area
   and the database's **external** connection string as `DATABASE_URL` (runbook, "Commands"):
   `python manage.py createsuperuser`, `seed_demo_data`, `seed_demo_history`, `train_model`.
4. Merge a trivial PR (for example a runbook typo). Expected: CI runs on the `main` commit; the
   web service deploys after it passes; live within 15 minutes (SC-001).
5. Push a branch whose CI fails and open a PR: nothing deploys (only `main` deploys, and only
   after checks pass).

## S2. Full flow with the deployed frontend (US2, done-when)

Prerequisites from the frontend team: Vercel production deploy with `NEXT_PUBLIC_API_URL=$API`,
the Turnstile widget with the production hostname, and the secret key given to us.

1. Warm the service (`/health/ready`, about a minute after idle), open
   https://posgrado-fisi-crm.vercel.app and register a prospect with an allow-listed email.
   Expected: success screen at once; the confirmation arrives within one minute (SC-009).
2. Sign in to `/portal/` as `personal@posgrado.demo`: the prospect is on the Kanban board under
   "Nuevo". Move it to "Contactado", add a note, set a follow-up; reload: all persisted.
3. Sign in as `director@posgrado.demo`, open "IA y Analítica": indicators, history by cycle and
   predictions load; the model version matches `train_model`'s output.
4. Ask the public assistant a question: fallback answer (Gemini off).
5. Browser console: no CORS or network errors.

Record results in the validation log below.

## S3. Security checklist (US3)

Run C1–C17 from [security-checklist.md](contracts/security-checklist.md) and fill a results table
in `docs/operations/security-checklist.md`. Expected: all pass or have an accepted exception.

## S4. Email on staging (US4)

1. Register with a non-allow-listed address: logs show `email captured` with the lead reference
   only; nothing delivered.
2. From the team machine (runbook, "Commands"): `python manage.py run_scheduled_jobs --digest-now`.
   Expected: `1 enviado` per allow-listed staff recipient, and the digest in the inbox within a
   minute. Run it again: `ya enviado hoy`, nothing sent.
3. Search the Render logs for the test prospects' addresses and names: not found.

## S5. Client IP behind the proxy (R9)

```bash
for i in 1 2 3 4 5 6; do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST $API/api/v1/auth/token/ \
    -H "X-Forwarded-For: 203.0.113.$i" -H 'Content-Type: application/json' \
    -d '{"username":"nobody@posgrado.demo","password":"wrong"}'
done
```

Expected: the 6th request returns 429 even though the spoofed header changes every time. Then,
from a second network (phone hotspot), the same request with another username
(`otro@posgrado.demo`, so the per-account throttle does not interfere) returns 401, not 429
(separate bucket). If the second network gets 429, set `NUM_PROXIES=2` and repeat.

## S6. Load smoke test (US6)

```bash
SMOKE_PASSWORD=… python tools/smoke_registration.py --base-url $API \
  --email personal@posgrado.demo --warm
```

Expected: `Result: PASS` (0 server errors, p95 < 1 s over 60 registrations in 5 minutes;
SC-005). Then reset demo data (runbook) and confirm the Kanban shows only demo leads.

## S7. Runbook drill and training (US5)

- A team member who did not run S1 follows the runbook to reset demo data and to rotate
  `DEMO_USER_PASSWORD`, unaided, in under 1 hour (SC-003).
- Training session on staging with UPG staff and the Director; fill
  `docs/manuals/registro-capacitacion.md`. Each attendee completes the manual's core tasks
  unaided (SC-008).

## S8. Tear-down (after training)

Follow the runbook's tear-down: delete the web service, database and environment group, and the
local env file with the staging values. Expected: the Render dashboard is empty for this
project; the frontend team is told the API is gone. Render billing shows $0 (SC-006).

## Validation log

| Date | Check | Result | Limit / follow-up |
|---|---|---|---|
| 2026-12-07 | `render.yaml` | Parsed with PyYAML; checked resource count, plans, region, deployment trigger, 18 environment variables and all 10 dashboard placeholders against the contract | Render CLI was unavailable. Run `render blueprints validate render.yaml` at T018. |
| 2026-12-07 | Demo admin banner | Test failed before implementation, then passed for login and index with demo mode on and off | Frontend team should review final screen labels in the manuals. |
| 2026-12-07 | Local Gmail API confirmation | Gmail API accepted the allow-listed message; `confirmation_sent_at` was set. The user confirmed inbox arrival at 09:37 local time, the same minute as the send. A non-allow-listed registration logged `email captured` and made zero API calls. The disposable database was dropped. | Inbox receipt was confirmed by the user because the send-only OAuth scope cannot inspect the inbox. No addresses or credentials were recorded here. |
| 2026-12-07 | T030 local smoke on Compose web + PostgreSQL 16 | `Registrations: 10 sent · 10 created (201) · 0 client errors (4xx) · 0 server errors (5xx/network)`; `Latency: p50 27 ms · p95 165 ms · max 165 ms`; `Result: PASS (0 server errors, p95 < 1000 ms)` | The temporary database was reset by rebuilding its schema, rerunning migrations and seeding; its 2 groups, 7 programs, current cycle and 62 demo leads were verified, then the database was dropped. A `flush` attempt showed it cannot restore data-migration rows; the runbook now uses the tested reset procedure. |
