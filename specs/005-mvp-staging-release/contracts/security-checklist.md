# Contract: staging security checklist

Lives in `docs/operations/security-checklist.md` with one results table per run (date, commit,
who ran it). FR-015, SC-004. `$API` is the staging URL.

| # | Check | How | Pass when |
|---|---|---|---|
| C1 | Framework deploy checks | the start-up log of the latest deploy shows the check passed; or locally with the staging settings: `python manage.py check --deploy --fail-level WARNING` | exit 0, no warnings |
| C2 | Debug off | `curl -s $API/api/v1/no-such-page/` and `curl -s $API/no-such-page/` | 404 JSON envelope and the plain "Not Found" page; no traceback or settings |
| C3 | HTTPS redirect | `curl -sI http://<host>/gestion/login/` (`/health/*` is exempt from the redirect for Render's health check) | 301 to `https://` |
| C4 | Security headers | `curl -sI $API/health/live` | `Strict-Transport-Security` with `max-age=31536000; includeSubDomains; preload`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, `Cross-Origin-Opener-Policy` |
| C5 | Secure cookies | sign in to `/gestion/`, inspect cookies | `sessionid` and `csrftoken` are `Secure`; `sessionid` `HttpOnly` |
| C6 | CORS allowed | preflight `OPTIONS $API/api/v1/leads/` with `Origin: https://posgrado-fisi-crm.vercel.app` | `Access-Control-Allow-Origin` echoes it |
| C7 | CORS denied | same with `Origin: https://evil.example` and with another Vercel project's preview origin | no `Access-Control-Allow-Origin` |
| C8 | Token lifetime | sign in, decode the access token's payload | `exp − iat = 28800` s; no refresh endpoint |
| C9 | Deny by default | `GET $API/api/v1/leads/` without a token | 401 envelope |
| C10 | Throttling sees the real client | quickstart S5 | spoofed `X-Forwarded-For` does not reset the login throttle; two networks have separate buckets |
| C11 | Real bot check | public registration with a fake token | 400 bot-check error (no fake verifier) |
| C12 | No secrets in the repo | `git grep` for the secret variable names with values; review `render.yaml` | only `sync: false` declarations |
| C13 | No personal data in logs | after the end-to-end test, search the Render logs for the test prospect's name, email and phone | not found |
| C14 | Email limited to the allow-list; no email content in logs | register with a non-allow-listed address, then with an allow-listed one; search the logs for both addresses and names | first: `email captured`, nothing delivered; second: delivered; neither address nor name in the logs |
| C15 | Assistant provider off | ask the assistant a question | fallback answer; logs show no provider call |
| C16 | Admin restricted | sign in to `/gestion/` as `personal@posgrado.demo` | refused (not staff) |
| C17 | Demo banner | open `/gestion/` login and index | banner visible |

An item that cannot pass is recorded with the reason, the risk and who accepted it.
