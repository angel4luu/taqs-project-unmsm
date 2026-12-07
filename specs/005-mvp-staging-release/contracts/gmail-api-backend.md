# Contract: Gmail API email backend

Decision: [research.md](../research.md) R5, ADR-0014 (proposed). Standard library only.

## Location and selection

- `apps/notifications/backends.py`: `class GmailAPIBackend(BaseEmailBackend)`.
- `config/settings/base.py`, after `EMAIL_URL` is read:
  - `EMAIL_BACKEND = env("EMAIL_BACKEND", default=EMAIL_BACKEND)` (an explicit backend wins over
    `EMAIL_URL`);
  - `GMAIL_API_CLIENT_ID`, `GMAIL_API_CLIENT_SECRET`, `GMAIL_API_REFRESH_TOKEN` (env, default
    `""`).
- Staging: `EMAIL_BACKEND=apps.notifications.backends.GmailAPIBackend`, the three secrets,
  `DEFAULT_FROM_EMAIL="Posgrado FISI (demo) <team-gmail-address>"`. Local and test settings are
  unchanged (Mailpit, locmem).

## Behaviour

`send_messages(messages) -> int`:

1. If there are no messages, return 0.
2. Get an access token: `POST https://oauth2.googleapis.com/token` (form-encoded:
   `grant_type=refresh_token`, `client_id`, `client_secret`, `refresh_token`). Cache it in the
   backend instance until 60 s before `expires_in`. One instance serves one `send_messages`
   call (Django's default), so a module-level cache keyed by client ID keeps the token across
   requests in the same process.
3. For each message: `POST https://gmail.googleapis.com/gmail/v1/users/me/messages/send` with
   header `Authorization: Bearer <token>`, JSON body `{"raw": base64url(message.message().as_bytes())}`
   (no padding stripping needed; Gmail accepts standard base64url). Recipients come from the
   MIME `To`/`Cc` headers; Bcc is not used by feature 003.
4. On HTTP 401 from the send call, refresh the token once and retry that message once.
5. Count messages accepted (HTTP 200).
6. Timeouts: every request uses `settings.EMAIL_TIMEOUT` (5 s).

Errors:

- Network errors and non-2xx responses raise `OSError` subclasses (`urllib.error.URLError`,
  `HTTPError`, or `TimeoutError`), which `send_confirmation` and `send_digests` already catch
  and log as failures (exception class only).
- With `fail_silently=True`, errors are swallowed and the message is not counted.
- Missing credentials raise `ImproperlyConfigured` on first use (and `core.W010` catches it at
  start-up).
- The backend never logs tokens, recipients or message content.

## Tests (test-first, `apps/notifications/tests/test_gmail_backend.py`)

`urllib.request.urlopen` is mocked; no network.

- Sends one message: one token call with the refresh-token form, one send call with the bearer
  header and a `raw` body that decodes to a MIME message with the right `To`, `From`, subject and
  both text and HTML parts; returns 1.
- Two messages in one call → one token call, two send calls, returns 2.
- Token reused across calls until it is about to expire, then refreshed.
- HTTP 401 on send → one token refresh and one retry; success returns 1.
- HTTP 500 or a timeout on send → raises an `OSError` subclass; with `fail_silently=True` returns
  0 and raises nothing.
- Missing credentials → `ImproperlyConfigured`.
- Through feature 003's path: with the backend selected and `urlopen` mocked, a web registration
  sets `confirmation_sent_at`; a mocked failure leaves it empty and logs `confirmation failed`
  with no address or token.
- Log capture during all of the above contains no token, address or body.

## One-off setup (runbook)

1. Google Cloud console (free), signed in as the team Gmail account: new project → enable the
   Gmail API.
2. OAuth consent screen: user type External, status Testing, scope
   `https://www.googleapis.com/auth/gmail.send`, test user = the team Gmail address.
3. Credentials → OAuth client ID, type Web application, authorised redirect URI
   `https://developers.google.com/oauthplayground`.
4. OAuth 2.0 Playground → settings → "Use your own OAuth credentials" → authorise the
   `gmail.send` scope as the team account → exchange the code → copy the refresh token.
5. Put the client ID, client secret and refresh token in Render's dashboard (`sync: false`).
6. The token expires after 7 days in Testing status: repeat step 4 if staging lives longer.
