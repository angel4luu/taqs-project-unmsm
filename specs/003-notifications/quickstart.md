# Quickstart: validate Email Notifications (003)

Runs on Docker Compose (`web`, `db`, `mailpit`). Mailpit's inbox is at http://localhost:8025 (API:
`http://localhost:8025/api/v1/messages`). Contracts: [run_scheduled_jobs.md](contracts/run_scheduled_jobs.md),
[emails.md](contracts/emails.md).

## Setup

```bash
cp .env.example .env            # local values only; EMAIL_URL points at mailpit
docker compose up --build -d
docker compose exec web python manage.py seed_demo_data     # demo users and ~60 leads, backdated (R13)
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
subject `Recibimos tu solicitud · Posgrado FISI (PG-…)`, with the program, brochure link, contact
block and privacy link; HTML and text parts. The lead's `confirmation_sent_at` is set. Registering
again with the same data sends nothing more.

Variants: `"program":"orientacion"` → orientation text, no brochure; staff quick-add (with a staff
token) → no email.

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
