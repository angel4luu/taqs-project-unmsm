# Contract: deployment checks and demo banner

Decisions: [research.md](../research.md) R3, R4, R7, R13.

## Deployment checks (`apps/core/checks.py`)

Registered with `@register(Tags.security, deploy=True)`: they run only with
`manage.py check --deploy`. All are **warnings**, so CI's `check --deploy` (which has no
Turnstile secret) still exits 0, while `bin/start-web.sh` on Render runs
`check --deploy --fail-level WARNING` and refuses to start.

| ID | Condition (warning when…) | Message (English, technical) |
|---|---|---|
| `core.W001` | `TURNSTILE_SECRET_KEY` is empty | `TURNSTILE_SECRET_KEY is not set; public registration cannot verify the bot check.` |
| `core.W002` | `TURNSTILE_SECRET_KEY` starts with `1x0000`, `2x0000` or `3x0000` (Cloudflare test secrets) | `TURNSTILE_SECRET_KEY is a Cloudflare test secret.` |
| `core.W003` | `TURNSTILE_VERIFIER` is not the default `apps.intake.turnstile.verify` | `TURNSTILE_VERIFIER is not the real verifier.` |
| `core.W004` | `CORS_ALLOWED_ORIGINS` and `CORS_ALLOWED_ORIGIN_REGEXES` are both empty, or any origin is not `https://` | `CORS must list the frontend's HTTPS origins.` |
| `core.W005` | `ALLOWED_HOSTS` is empty or contains `*` | `ALLOWED_HOSTS must list the service's hostnames.` |
| `core.W006` | `PORTAL_BASE_URL` does not start with `https://` | `PORTAL_BASE_URL must be the frontend's HTTPS address.` |
| `core.W007` | `ASSISTANT_GEMINI_ENABLED` is true and `ASSISTANT_GEMINI_APPROVED` is false | `The assistant's external provider is enabled without approval.` |
| `core.W008` | `DEMO_ENVIRONMENT` is true, the email backend is not the console, locmem or dummy backend, and `EMAIL_ALLOWED_RECIPIENTS` is empty | `A demo environment must not send real email without an allow-list.` |
| `core.W009` | the email backend is Django's console backend | `The console email backend prints email content to the logs; configure a real or dummy backend.` |
| `core.W011` | `TURNSTILE_DEMO_BYPASS` is true and `DEMO_ENVIRONMENT` is false | `TURNSTILE_DEMO_BYPASS is only allowed in a demo environment.` |
| `core.W010` | `EMAIL_BACKEND` is the Gmail API backend and any of `GMAIL_API_CLIENT_ID`, `GMAIL_API_CLIENT_SECRET`, `GMAIL_API_REFRESH_TOKEN` is empty | `The Gmail API email backend needs its client ID, client secret and refresh token.` |

Messages name settings only, never values (no secrets in logs).

**Demo bypass** (added 2026-12-07): the deployed frontend sends no Turnstile token. With
`TURNSTILE_DEMO_BYPASS=true` **and** `DEMO_ENVIRONMENT=true`, `apps.intake.turnstile.get_verifier()`
returns `demo_bypass` (accepts every anonymous registration; throttling unchanged), and W001–W003
are replaced by the non-fatal notice `core.I001` (`TURNSTILE_DEMO_BYPASS is on: public
registration skips the bot check (demo environment only).`), so the start-up log shows it. Outside
a demo environment the flag is ignored at runtime and `core.W011` refuses to start.

## Settings

- `DEMO_ENVIRONMENT = env.bool("DEMO_ENVIRONMENT", default=False)` in `base.py`;
  `.env.example` sets it to `true`.
- `production.py`: if `RENDER_EXTERNAL_HOSTNAME` is set, append it to `ALLOWED_HOSTS`; and
  `SECURE_REDIRECT_EXEMPT = [r"^health/"]`, so Render's plain-HTTP health check reaches the
  readiness view instead of getting a 301 (a redirect would count as healthy even with the
  database down).

## Start command (`bin/start-web.sh`)

```text
if RENDER == "true": manage.py check --deploy --fail-level WARNING   (exit ≠ 0 → stop)
manage.py migrate --noinput
manage.py createcachetable
exec gunicorn …
```

Locally (`RENDER` unset) the behaviour is unchanged.

## Demo banner

- Context processor `apps.core.context_processors.environment` → `{"demo_environment": bool}`.
- `templates/admin/base_site.html` (project `TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]`)
  extends `admin/base_site.html`'s parent behaviour and, when `demo_environment` is true, shows at
  the top of every admin page, including the login page:

  > **Entorno de demostración**: los datos son ficticios. No registre datos personales reales.

- With `DEMO_ENVIRONMENT=false` no banner markup is rendered.

## Tests (test-first)

- Each `core.W00x`: warns under the bad setting, silent under the good one; messages contain no
  setting values.
- `check --deploy` without the deploy flag does not run them (plain `check` stays silent).
- Banner present on the admin login and index pages when `DEMO_ENVIRONMENT=True`, absent when
  `False`.
- `ALLOWED_HOSTS` gains `RENDER_EXTERNAL_HOSTNAME` under production settings (settings test with
  the env var set).
