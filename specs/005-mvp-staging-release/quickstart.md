# Quickstart: validate the MVP staging release (005)

Contracts: [render-blueprint.md](contracts/render-blueprint.md),
[deploy-checks.md](contracts/deploy-checks.md), [smoke-test.md](contracts/smoke-test.md),
[security-checklist.md](contracts/security-checklist.md). Full procedures:
`docs/operations/staging-runbook.md`.

## L. Local checks before the rehearsal

```bash
docker compose exec web uv run pytest apps/core           # deploy checks, banner, hosts
render blueprints validate render.yaml                    # Render CLI 2.7+
# Simulate Render's start-up refusal: no Turnstile secret → the start command must stop.
docker compose run --rm -e RENDER=true -e DJANGO_SETTINGS_MODULE=config.settings.production \
  -e DJANGO_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(50))')" \
  web sh bin/start-web.sh; echo "exit $?"
```

Expected: tests pass; the blueprint validates; the start command prints `core.W001` (and other
warnings for unset values) and exits non-zero before migrating. Open http://localhost:8000/gestion/
with `DEMO_ENVIRONMENT=true` and see the "Entorno de demostración" banner.

## S1. Deploy rehearsal (US1)

1. Render dashboard → New → Blueprint → this repo, branch `main`. Enter every `sync: false`
   value (runbook, "Secrets").
2. Wait for the web service to turn "Live". `curl -s $API/health/ready` → 200.
3. Cron job `crm-scheduler` → Shell: `python manage.py createsuperuser`, `seed_demo_data`,
   `seed_demo_history`, `train_model`. Record the database's creation date in the runbook.
4. Merge a trivial PR (for example a runbook typo). Expected: CI runs on the `main` commit; both
   services deploy after it passes; live within 15 minutes (SC-001).
5. Push a branch whose CI fails and open a PR: nothing deploys (only `main` deploys, and only
   after checks pass).

## S2. Full flow with the deployed frontend (US2, done-when)

Prerequisites from the frontend team: Vercel production deploy with `NEXT_PUBLIC_API_URL=$API`,
the Turnstile widget with the production hostname, and the secret key given to us.

1. Warm the service (`/health/ready`), open https://posgrado-fisi-crm.vercel.app, register a
   prospect with an allow-listed email. Expected: success screen; confirmation email arrives.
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

## S4. Scheduler (US4)

Render → `crm-scheduler` → Events/Logs for a weekday morning. Expected: a run every 15 minutes,
each exiting 0; after 08:00 Lima (13:00 UTC) one run reports `1 enviado` per allow-listed staff
recipient, later runs `ya enviado hoy`. Check the inbox: one digest.

Email port check (R5): the confirmation in S2.1 arrived within seconds → port 2525 works from
the free web service. If it arrived only after the next scheduler run, apply R5's fallback.

## S5. Client IP behind the proxy (R9)

```bash
for i in 1 2 3 4 5 6; do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST $API/api/v1/auth/token/ \
    -H "X-Forwarded-For: 203.0.113.$i" -H 'Content-Type: application/json' \
    -d '{"username":"nobody@posgrado.demo","password":"wrong"}'
done
```

Expected: the 6th request returns 429 even though the spoofed header changes every time. Then,
from a second network (phone hotspot), the same request with another username (`otro@posgrado.demo`, so the per-account throttle does not interfere) returns 401, not 429 (separate bucket).
If the second network gets 429, set `NUM_PROXIES=2` and repeat.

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

## Validation log

(Filled during implementation.)
