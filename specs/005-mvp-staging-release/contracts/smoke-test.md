# Contract: `tools/smoke_registration.py`

Decision: [research.md](../research.md) R10. Standard library only; not part of the Django
project (not under `apps/`, not collected by pytest).

## Usage

```bash
python tools/smoke_registration.py \
  --base-url https://crm-backend-stg.onrender.com \
  --email personal@posgrado.demo \
  [--count 60] [--duration 300] [--workers 4] [--warm]
```

The password is read from the `SMOKE_PASSWORD` environment variable (never a flag, so it does
not land in shell history).

## Behaviour

1. `--warm`: GET `/health/ready` until 200 (max 120 s) before timing anything.
2. POST `/api/v1/auth/token/` with `{"username": <email>, "password": …}` (the portal's sign-in) → access token.
3. Send `--count` staff quick-add registrations to `POST /api/v1/registrations/`, spread evenly
   over `--duration` seconds across `--workers` threads. Each body follows feature 001's
   registration contract with `channel: "whatsapp"`, a unique phone `9 8xx xxx xxx`,
   `email: smoke.NNN@example.com`, `first_name: "Smoke"`, `last_name: "Test NNN"`.
4. Record status and latency per request.

## Output

```text
Registrations: 60 sent · 60 created (201) · 0 client errors (4xx) · 0 server errors (5xx)
Latency: p50 180 ms · p95 420 ms · max 900 ms
Result: PASS (0 server errors, p95 < 1000 ms)
```

Exit code 0 on PASS, 1 on FAIL (any 5xx, or p95 ≥ 1000 ms; SC-005). Prints no personal data
(the data is synthetic anyway) and never prints the token.

## After the run

Reset staging (runbook "Reset demo data"), because quick-add history cannot be deleted through
the API (append-only). The `@example.com` addresses guarantee no email is sent.
