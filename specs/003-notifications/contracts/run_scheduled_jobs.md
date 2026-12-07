# Contract: `manage.py run_scheduled_jobs`

The interface the Render cron job (005) and developers rely on. No HTTP API is added by 003.

## Invocation

```text
python manage.py run_scheduled_jobs [--dry-run] [--digest-now]
```

| Option | Effect |
|---|---|
| (none) | Retry pending confirmations; send the digest if due (Lima weekday in `DIGEST_WEEKDAYS` and time ≥ `DIGEST_SEND_AFTER`) |
| `--digest-now` | Send the digest even outside the weekday/time window. Still at most once per recipient per Lima day |
| `--dry-run` | Report what would be done. Sends nothing, writes nothing (no `confirmation_sent_at`, no `DigestDelivery` rows) |

Cron (declared in 005's `render.yaml`): `*/15 * * * *` (UTC), same image as the web service.

## Behaviour per run

1. **Confirmations**: candidates are leads with `confirmation_requested_at` between 24 hours and
   2 minutes ago and `confirmation_sent_at` null. A qualifying web re-registration refreshes the
   request time even when the lead was created earlier or first added by staff. Each goes through
   `send_confirmation` (lock, deliverability check, send or capture, set `confirmation_sent_at`).
   Undeliverable addresses are skipped and counted.
2. **Digest** (if due or `--digest-now`): per recipient with at least one lead, send at most once per
   Lima day (`DigestDelivery`). Recipients already sent today are counted as already sent.

Both parts always run; a failure in one does not stop the other.

## Output (stdout, Spanish, counts only)

```text
Confirmaciones: 3 pendientes · 2 enviadas · 1 retenida (lista permitida) · 0 sin correo válido · 0 fallidas
Resumen diario: 2 destinatarios · 1 enviado · 1 ya enviado hoy · 0 fallidos
```

When the digest is not due:

```text
Resumen diario: no corresponde ahora (lunes a sábado desde las 08:00, hora de Lima)
```

With `--dry-run`, each line starts with `(simulación)` and reports what would be sent.

The output and the logs never contain names, email addresses, phone numbers or subjects.

## Exit status

| Status | When |
|---|---|
| 0 | Every part finished; individual undeliverable or captured emails are not failures |
| 1 (`CommandError`) | At least one confirmation or digest send failed, or a part raised; the message lists which part failed, by count |
