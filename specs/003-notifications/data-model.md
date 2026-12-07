# Data Model: Email Notifications (003)

One new table and one nullable field on the existing lead. See [research.md](research.md) for the
reasons.

## 1. New: `notifications.DigestDelivery`

Marks that a staff member's daily digest for a given Lima date was sent (R10).

| Field | Type | Rules |
|---|---|---|
| `id` | big auto | |
| `recipient` | FK → `accounts.User`, `on_delete=CASCADE` | the staff member |
| `day` | date | Lima calendar date of the digest |
| `sent_at` | datetime, null | null until sent (or captured by the allow-list); a later run that day retries while null |
| `created_at` | datetime, `auto_now_add` | |

- Unique constraint `one_digest_per_recipient_per_day` on `(recipient, day)`.
- No content, no address, no counts: only who and which day.
- Never edited except `sent_at` going from null to a time, once. Not exposed through the API;
  read-only in the admin for superusers (optional, for support).
- Migration `apps/notifications/migrations/0001_initial.py`, reversible.

State per row: **pending** (`sent_at` null) → **sent** (`sent_at` set). There is no failed state; a
failure leaves the row pending and is logged (R12).

## 2. Lead confirmation request field and existing fields

Add `Lead.confirmation_requested_at` (`DateTimeField(null=True, blank=True)`) in a reversible
`apps/leads/migrations/0003_lead_confirmation_requested_at.py` migration. Existing rows remain
null. `register_lead()` sets it for a new web lead and refreshes it when an unconfirmed lead is
re-registered through the web form, inside the registration transaction. Staff, import and
synthetic registrations do not set it. A web re-registration after confirmation does not refresh
it or send again. This field is not added to the API response.

| Model.field | Used for |
|---|---|
| `Lead.confirmation_sent_at` | set once when the confirmation is sent or captured (R3, R5); null means pending |
| `Lead.confirmation_requested_at` | latest unsent web registration; 24-hour retry window (R4) |
| `Lead.created_via` | exclude synthetic or imported demo records from confirmation (R4) |
| `Lead.created_at` | "sin atender" age |
| `Lead.stage` | open leads only; `new` for "sin atender" |
| `Lead.follow_up_at` | "seguimientos para hoy o vencidos" (Lima date ≤ today) |
| `Lead.last_activity_at` | "sin actividad" (older than 3 days) |
| `Lead.assigned_to` | digest recipient only when active, in "Personal UPG", outside "Director", and with an email (R9) |
| `Lead.public_id` | reference code in the confirmation, portal link, and the only lead identifier in logs |
| `Lead.program` (`name`, `brochure_url`) | confirmation content; null means orientation |
| `Lead.preferred_contact` | confirmation content |
| `Prospect.first_name`, `last_name`, `email_normalized` | greeting, digest line, recipient address |
| `User.email`, `is_active`, groups | digest recipients ("Personal UPG") |

## 3. New `leads` service for demo dates (R13)

`leads.services.backdate_lead(public_id, created_at, first_response)`: moves a just-created demo
lead's `created_at`, its `StageTransition.created_at` and `FollowUpNote.created_at` values back in
time, keeping their order, so the first contact (first transition out of `new` or first contact
note) comes `first_response` after creation; then recomputes `first_contacted_at` and
`last_activity_at`. Guards: `DEMO_DATA_ALLOWED` must be true, the lead must be less than an hour
old, the new dates must be earlier than the current ones. Used only by `seed_demo_data`.

## 4. Signal (R1)

`apps/leads/signals.py`: `lead_registered = Signal()`, sent by `register_lead()` with
`lead`, `created` (bool) and `source` (`ConsentSource`). Receivers must not write leads; the
`notifications` receiver only schedules `send_confirmation` with `transaction.on_commit`.

## 5. Settings (R6)

| Setting | Default | Notes |
|---|---|---|
| `EMAIL_URL` | `consolemail://` (base), `smtp://mailpit:1025` (local), locmem (test) | provider chosen in 005 |
| `EMAIL_TIMEOUT` | `5` | seconds |
| `DEFAULT_FROM_EMAIL` | `Posgrado FISI <admision@posgrado.demo>` | demo value |
| `NOTIFICATIONS_REPLY_TO` | `admision@posgrado.demo` | demo value |
| `EMAIL_ALLOWED_RECIPIENTS` | empty (deliver all) | staging: team and Director addresses (FR-017a) |
| `NOTIFICATIONS_UNDELIVERABLE_DOMAINS` | `example.com, example.net, example.org, .invalid, .test, .example, .localhost` | plus `PLACEHOLDER_EMAIL_DOMAIN` |
| `PORTAL_BASE_URL` | `http://localhost:3000` | portal links (`/portal/interesado/?id=…`) and privacy page (`/privacidad/`) |
| `UPG_CONTACT_EMAIL`, `UPG_CONTACT_WHATSAPP`, `UPG_CONTACT_HOURS` | demo values | until the UPG confirms them |
| `DIGEST_UNATTENDED_HOURS` | `48` | |
| `DIGEST_INACTIVE_DAYS` | `3` | |
| `DIGEST_SEND_AFTER` | `08:00` | Lima time |
| `DIGEST_WEEKDAYS` | `0-5` | Monday = 0; Monday to Saturday |
