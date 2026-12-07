# Staging security checklist

Run against the demo-only staging URL (`API=https://…`) before training. Record results without passwords, tokens, names, email addresses, phone numbers or request bodies. Use [quickstart S3](../../specs/005-mvp-staging-release/quickstart.md) and the [contract](../../specs/005-mvp-staging-release/contracts/security-checklist.md).

| ID | Check | How | Pass criteria |
|---|---|---|---|
| C1 | Framework deploy checks | Review latest startup log, or run `python manage.py check --deploy --fail-level WARNING` with staging settings | Exit 0; no warnings |
| C2 | Debug off | Request missing API and HTML paths | API 404 JSON envelope and plain HTML “Not Found”; no traceback or settings |
| C3 | HTTPS redirect | `curl -sI http://<host>/gestion/login/` (not `/health/*`, which is exempt so Render's plain-HTTP health check reaches it) | 301 to HTTPS |
| C4 | Security headers | `curl -sI "$API/health/live"` | HSTS `max-age=31536000; includeSubDomains; preload`, `nosniff`, Referrer-Policy, `X-Frame-Options: DENY`, Cross-Origin-Opener-Policy |
| C5 | Secure cookies | Sign in to `/gestion/` and inspect browser cookies | Session and CSRF cookies Secure; session cookie HttpOnly |
| C6 | CORS allowed | Preflight `OPTIONS $API/api/v1/leads/` with the production Vercel origin | `Access-Control-Allow-Origin` echoes it |
| C7 | CORS denied | Repeat with `https://evil.example` and another project's Vercel preview | No `Access-Control-Allow-Origin` |
| C8 | Token lifetime | Decode a demo staff access token locally | `exp − iat = 28800` seconds; no refresh endpoint |
| C9 | Deny by default | GET `$API/api/v1/leads/` without a token | 401 JSON envelope |
| C10 | Client IP throttle | Run quickstart S5 from two networks; vary spoofed `X-Forwarded-For` | Sixth failure is 429 despite spoofing; other network has a separate bucket |
| C11 | Real bot check | Submit public registration with a fake Turnstile token | 400 bot-check error; no fake verifier |
| C12 | No committed secrets | Review `render.yaml` and `git grep` for secret assignments | Only `sync: false` declarations; no secret values |
| C13 | No personal data in logs | After a fictional end-to-end registration, search Render logs for its test name, address and phone | None found |
| C14 | Email allow-list and log privacy | Try a non-allow-listed and an allow-listed fictional registration; inspect delivery and logs | First is captured only, second delivered; no names, addresses or email bodies in logs |
| C15 | Assistant provider off | Ask the public assistant a question and inspect logs | Fallback answer; no Gemini call |
| C16 | Admin restricted | Sign in to `/gestion/` as the demo Personal UPG account | Access refused |
| C17 | Demo banner | Open `/gestion/login/` and the authenticated admin index | Spanish demo banner visible on both |

## Accepted exceptions

Record any item that cannot pass with its reason, risk, accepting person, date and follow-up. An unaccepted exception is a failed check. Do not enter real personal data in the evidence.

| Item | Reason | Risk | Accepted by | Date | Follow-up |
|---|---|---|---|---|---|
| C11 Real bot check | The deployed frontend has no Turnstile widget; staging runs with `TURNSTILE_DEMO_BYPASS=true` (start-up shows `core.I001`) | Bots can submit the public form during the demo days. Data is fictitious, throttling limits each client, email only reaches the allow-list; a reset removes junk leads | Group 9 (team decision) | 2026-12-07 | Set `TURNSTILE_DEMO_BYPASS=false` and a real `TURNSTILE_SECRET_KEY` once the widget ships; never carry the flag to an environment with real data |

## Results template

Copy this table for each run. Enter `PASS`, `FAIL`, or `EXCEPTION` and a short, non-sensitive evidence reference for every item.

| Date | Commit | Run by | Item | Result | Evidence |
|---|---|---|---|---|---|
| | | | C1 | | |
| | | | C2 | | |
| | | | C3 | | |
| | | | C4 | | |
| | | | C5 | | |
| | | | C6 | | |
| | | | C7 | | |
| | | | C8 | | |
| | | | C9 | | |
| | | | C10 | | |
| | | | C11 | | |
| | | | C12 | | |
| | | | C13 | | |
| | | | C14 | | |
| | | | C15 | | |
| | | | C16 | | |
| | | | C17 | | |
