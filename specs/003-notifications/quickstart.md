# Quickstart: validate Email Notifications (003)

Runs on Docker Compose (`web`, `db`, `mailpit`). Mailpit's inbox is at http://localhost:8025 (API:
`http://localhost:8025/api/v1/messages`). Contracts: [run_scheduled_jobs.md](contracts/run_scheduled_jobs.md),
[emails.md](contracts/emails.md).

## Setup

```bash
cp .env.example .env            # local values only; EMAIL_URL points at mailpit
docker compose up --build -d
docker compose exec web python manage.py seed_demo_data     # demo users and ~60 leads, backdated (R13)
# The seeded catalog has no brochure URLs. Set a demo link to exercise Q1's brochure branch.
docker compose exec web python manage.py shell -c "from apps.catalog.models import Program; Program.objects.filter(code='mia').update(brochure_url='https://example.org/mia-brochure.pdf')"
```

Expected: seeding sends **no** email (demo addresses are `@example.com`, undeliverable by design).
Mailpit shows 0 messages.

## Q1. Confirmation on registration (US1, done-when)

Register through the API (or the frontend form in API mode) with a deliverable-looking address:

```bash
curl -s -X POST localhost:8000/api/v1/registrations/ -H 'Content-Type: application/json' -d '{
  "first_name":"María","last_name":"Prueba","email":"maria.prueba@correo.pe","phone":"987654321",
  "program":"mia","channel":"web","preferred_contact":"email","message":"","consent":true,
  "promo_opt_in":false,"turnstile_token":"XXXX.DUMMY.TOKEN.XXXX"}'
```

Expected: `201` with `PG-…`. Mailpit shows one message to `maria.prueba@correo.pe` within seconds,
subject `Recibimos tu solicitud · Posgrado FISI (PG-…)`, with the program, demo brochure link, contact
block and privacy link; HTML and text parts. The lead's `confirmation_sent_at` is set. Registering
again with the same data sends nothing more.

Variants: clear `mia.brochure_url` to check the email omits the brochure line;
`"program":"orientacion"` → orientation text, no brochure; staff quick-add (with a staff token)
→ no email.

## Q2. Failure and retry (US1)

```bash
docker compose stop mailpit
# register a new prospect as in Q1 (different email) → still 201, no delay beyond ~5 s
docker compose logs web | grep "confirmation failed"   # lead public ID and error class only
docker compose start mailpit
docker compose exec web python manage.py run_scheduled_jobs   # after 2 minutes
```

Expected: the run reports `1 enviada`; Mailpit shows the confirmation once; a second run reports 0
pending.

## Q3. Daily digest (US2, done-when)

```bash
docker compose exec web python manage.py run_scheduled_jobs --dry-run --digest-now
docker compose exec web python manage.py run_scheduled_jobs --digest-now
docker compose exec web python manage.py run_scheduled_jobs --digest-now
```

Expected: the dry run reports one recipient (`personal@posgrado.demo`, the only "Personal UPG"
member) and sends nothing. The second command sends one digest to that address, with the three
sections and counts that match the portal's "sin atender" and follow-up views; the Director gets
nothing. The third reports `1 ya enviado hoy` and sends nothing.

Without `--digest-now`, on Sunday or before 08:00 Lima time, the command reports
`no corresponde ahora`.

## Q4. Allow-list (FR-017a)

Set `EMAIL_ALLOWED_RECIPIENTS=@posgrado.demo` in `.env`, `docker compose up -d web`, then register
a new prospect as in Q1.

For staging in feature 005, configure the chosen provider in `EMAIL_URL` and a non-empty
`EMAIL_ALLOWED_RECIPIENTS` before enabling real delivery. The default empty allow-list is suitable
only for local Mailpit testing or a future production configuration that deliberately allows all
recipients.

Expected: no message in Mailpit for the prospect; the log shows `email captured` with the lead's
public ID; `confirmation_sent_at` is set and the next run does not retry it. The digest (Q3, on a
new day or after clearing today's `DigestDelivery` rows) still reaches `personal@posgrado.demo`.
Remove the setting afterwards.

## Q5. Logs carry no personal data (SC-006)

```bash
docker compose logs web | grep -E "maria\.prueba|correo\.pe|María|987654321" || echo "clean"
```

Expected: `clean`.

## Q6. Quality gates

The commands in `CLAUDE.md` (ruff, format, pytest with coverage, migrations check, spectacular,
`check --deploy`).

## Validation log — 2026-12-07

The Docker web image could not be rebuilt because PyPI DNS failed while fetching the locked
`psycopg-binary` wheel. The checks below used the repository's existing `.venv` against the same
Compose PostgreSQL 16 and Mailpit containers, with a local fake Turnstile verifier. No real
recipient addresses or secrets were used.

| Check | Observed result |
|---|---|
| Setup | Migrations applied; 62 demo leads seeded; Mailpit had 0 messages after seeding. |
| Q1 confirmation | Public registration returned 201 in 119 ms and reached Mailpit once. With a demo brochure URL set on `mia`, a second registration returned 201 in 88 ms; Mailpit's text and HTML parts both contained the brochure URL and privacy link. Re-registration sent no duplicate in the PostgreSQL tests. |
| Q2 outage and retry | With Mailpit stopped, registration returned 201 in 80 ms, logged only the lead reference and `ConnectionRefusedError`, and left confirmation pending. After Mailpit restarted and the 2-minute floor elapsed, `run_scheduled_jobs` reported 45 pending, 1 sent, 44 invalid demo addresses, 0 failed. The retry appeared once in Mailpit. Restarting Mailpit clears its in-memory inbox, so counts before and after restart are separate. |
| Q3 digest | `--dry-run --digest-now` reported 1 recipient without sending. `--digest-now` sent one digest with 2 unattended, 7 due/overdue and 32 inactive leads (41 total). A second run reported 1 already sent today and sent nothing. A normal run before 08:00 Lima reported `no corresponde ahora`. |
| Q4 allow-list | With `EMAIL_ALLOWED_RECIPIENTS=@posgrado.demo`, a public registration returned 201 and was logged as captured. `confirmation_sent_at` was set; Mailpit stayed at 2 messages before and after that check. |
| Q5 privacy | The full delivery-path privacy test checked command output and DEBUG logs for prospect and staff names and addresses; none appeared. Observed local JSON logs contained reference or internal IDs, counts and exception class only. |

## Validation log — 2026-12-07, real email with the frontend

Backend run locally against PostgreSQL 16 with a Gmail SMTP account in `EMAIL_URL` (app password,
revoked afterwards) and `EMAIL_ALLOWED_RECIPIENTS` set to one team mailbox. The frontend
(`posgrado-fisi-crm`) ran locally in API mode with a fake Turnstile verifier. Demo data seeded
and backdated; the Personal UPG user's email set to the team mailbox.

| Check | Observed result |
|---|---|
| Q1 confirmation | Registration through the frontend form returned 201 in about 2 s. The confirmation arrived in the team inbox (not spam) with program, contact block and privacy link; no brochure line, as the catalog has no brochure URLs. |
| Q2/Q3 scheduler | First `run_scheduled_jobs --digest-now`: 1 pending confirmation counted as without a valid address (a seeded `@example.com` lead), 0 failed; 1 digest sent. Second run: `1 ya enviado hoy`, exit 0. |
| Q3 digest | "Seguimiento del día lunes 7 de diciembre: 41 interesado(s) por atender" (2 unattended, 7 follow-ups, 32 inactive). A link opened in a signed-in portal tab showed the right lead. |
| Q4 allow-list | Only the allow-listed mailbox received mail. |

Findings: the portal keeps its session per tab, so a digest link opened from the mail client asks
to sign in, and after sign-in it lands on `/portal/` instead of the lead (frontend). The seed could
set an overdue follow-up date before a fresh lead's creation date, and the follow-up line read
"En seguimiento · seguimiento: …"; both fixed in this feature.
