"""Gmail API email backend (feature 005, ADR-0014). Standard library only.

Render's free web services block the mail ports, so staging sends over HTTPS: an OAuth refresh
token is exchanged for an access token, and each message goes to `users.messages.send` as raw
MIME. Failures raise `OSError` subclasses, which feature 003 already treats as send failures.
Never logs tokens, recipients or content.
"""

import base64
import json
import threading
import time
import urllib.parse
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail.backends.base import BaseEmailBackend

TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
EXPIRY_MARGIN_SECONDS = 60
CREDENTIALS = ("GMAIL_API_CLIENT_ID", "GMAIL_API_CLIENT_SECRET", "GMAIL_API_REFRESH_TOKEN")

# One backend instance serves one send_messages call, so the token lives at module level,
# keyed by client ID: {client_id: (access_token, expires_at_monotonic)}.
_token_cache: dict[str, tuple[str, float]] = {}
_lock = threading.Lock()


class GmailAPIBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        credentials = self._credentials()
        sent = 0
        for message in email_messages:
            try:
                self._send(message, credentials)
            except OSError:
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent

    def _credentials(self):
        values = {name: getattr(settings, name, "") for name in CREDENTIALS}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ImproperlyConfigured(f"GmailAPIBackend needs {', '.join(missing)}.")
        return values

    def _send(self, message, credentials):
        raw = base64.urlsafe_b64encode(message.message().as_bytes()).decode("ascii")
        body = json.dumps({"raw": raw}).encode()
        try:
            self._post_message(body, self._token(credentials))
        except HTTPError as error:
            if error.code != 401:
                raise
            self._post_message(body, self._token(credentials, refresh=True))

    def _post_message(self, body, token):
        request = Request(
            SEND_URL,
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=settings.EMAIL_TIMEOUT) as response:
            response.read()

    def _token(self, credentials, refresh=False):
        client_id = credentials["GMAIL_API_CLIENT_ID"]
        with _lock:
            cached = _token_cache.get(client_id)
            if cached and not refresh and time.monotonic() < cached[1]:
                return cached[0]
            form = urllib.parse.urlencode(
                {
                    "grant_type": "refresh_token",
                    "client_id": client_id,
                    "client_secret": credentials["GMAIL_API_CLIENT_SECRET"],
                    "refresh_token": credentials["GMAIL_API_REFRESH_TOKEN"],
                }
            ).encode()
            request = Request(
                TOKEN_URL,
                data=form,
                method="POST",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            with urlopen(request, timeout=settings.EMAIL_TIMEOUT) as response:
                payload = json.loads(response.read())
            token = payload["access_token"]
            expires_at = time.monotonic() + int(payload.get("expires_in", 3600))
            _token_cache[client_id] = (token, expires_at - EXPIRY_MARGIN_SECONDS)
            return token
