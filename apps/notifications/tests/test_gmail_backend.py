"""Gmail API email backend (feature 005, contracts/gmail-api-backend.md). No network."""

import base64
import json
import logging
import urllib.parse
from email import message_from_bytes
from io import BytesIO
from urllib.error import HTTPError

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives, get_connection

from apps.leads.domain import ConsentSource
from apps.leads.services import register_lead
from apps.leads.tests.test_signals import _data
from apps.notifications import backends

BACKEND = "apps.notifications.backends.GmailAPIBackend"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
SECRETS = ("cid-123", "csecret-456", "rtoken-789", "atoken-abc", "atoken-new")
ADDRESS = "ana.lopez@correo.pe"
BODY_TEXT = "Cuerpo privado del mensaje"


class FakeResponse:
    def __init__(self, payload, status=200):
        self.status = status
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeGoogle:
    """Records requests; answers the token and send endpoints from scripted queues."""

    def __init__(self, tokens=("atoken-abc",), sends=None):
        self.requests = []
        self.tokens = list(tokens)
        self.sends = list(sends or [])

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        if request.full_url == TOKEN_URL:
            return FakeResponse({"access_token": self.tokens.pop(0), "expires_in": 3599})
        outcome = self.sends.pop(0) if self.sends else "ok"
        if isinstance(outcome, BaseException):
            raise outcome
        if isinstance(outcome, int):
            raise HTTPError(request.full_url, outcome, "error", {}, BytesIO(b"{}"))
        return FakeResponse({"id": "m1", "labelIds": ["SENT"]})

    def calls(self, url):
        return [(r, t) for r, t in self.requests if r.full_url == url]


@pytest.fixture(autouse=True)
def gmail_settings(settings):
    settings.EMAIL_BACKEND = BACKEND
    settings.GMAIL_API_CLIENT_ID = "cid-123"
    settings.GMAIL_API_CLIENT_SECRET = "csecret-456"
    settings.GMAIL_API_REFRESH_TOKEN = "rtoken-789"
    settings.EMAIL_TIMEOUT = 5
    backends._token_cache.clear()
    yield settings
    backends._token_cache.clear()


def fake(monkeypatch, **kwargs):
    google = FakeGoogle(**kwargs)
    monkeypatch.setattr(backends, "urlopen", google)
    return google


def message(to=ADDRESS, subject="Asunto de prueba"):
    msg = EmailMultiAlternatives(
        subject=subject, body=BODY_TEXT, from_email="Posgrado FISI <team@gmail.com>", to=[to]
    )
    msg.attach_alternative(f"<p>{BODY_TEXT}</p>", "text/html")
    return msg


def decoded(request):
    raw = json.loads(request.data)["raw"]
    return message_from_bytes(base64.urlsafe_b64decode(raw))


def test_sends_one_message(monkeypatch):
    google = fake(monkeypatch)
    assert get_connection().send_messages([message()]) == 1

    ((token_req, _),) = google.calls(TOKEN_URL)
    form = urllib.parse.parse_qs(token_req.data.decode())
    assert form == {
        "grant_type": ["refresh_token"],
        "client_id": ["cid-123"],
        "client_secret": ["csecret-456"],
        "refresh_token": ["rtoken-789"],
    }
    ((send_req, _),) = google.calls(SEND_URL)
    assert send_req.get_header("Authorization") == "Bearer atoken-abc"
    mime = decoded(send_req)
    assert mime["To"] == ADDRESS
    assert mime["From"] == "Posgrado FISI <team@gmail.com>"
    assert mime["Subject"] == "Asunto de prueba"
    types = {part.get_content_type() for part in mime.walk()}
    assert {"text/plain", "text/html"} <= types


def test_two_messages_share_one_token(monkeypatch):
    google = fake(monkeypatch)
    assert get_connection().send_messages([message(), message(subject="Otro")]) == 2
    assert len(google.calls(TOKEN_URL)) == 1
    assert len(google.calls(SEND_URL)) == 2


def test_no_messages_makes_no_calls(monkeypatch):
    google = fake(monkeypatch)
    assert get_connection().send_messages([]) == 0
    assert google.requests == []


def test_token_reused_until_about_to_expire(monkeypatch):
    google = fake(monkeypatch, tokens=("atoken-abc", "atoken-new"))
    now = [1_000_000.0]
    monkeypatch.setattr(backends.time, "monotonic", lambda: now[0])
    get_connection().send_messages([message()])
    get_connection().send_messages([message()])
    assert len(google.calls(TOKEN_URL)) == 1

    now[0] += 3599 - 59
    get_connection().send_messages([message()])
    assert len(google.calls(TOKEN_URL)) == 2
    assert google.calls(SEND_URL)[-1][0].get_header("Authorization") == "Bearer atoken-new"


def test_401_refreshes_once_and_retries(monkeypatch):
    google = fake(monkeypatch, tokens=("atoken-abc", "atoken-new"), sends=[401, "ok"])
    assert get_connection().send_messages([message()]) == 1
    assert len(google.calls(TOKEN_URL)) == 2
    sends = google.calls(SEND_URL)
    assert len(sends) == 2
    assert sends[1][0].get_header("Authorization") == "Bearer atoken-new"


@pytest.mark.parametrize("failure", [500, 401, TimeoutError("timed out")])
def test_failures_raise_oserror(monkeypatch, failure):
    sends = [failure, failure]
    fake(monkeypatch, tokens=("atoken-abc", "atoken-new"), sends=sends)
    with pytest.raises(OSError):
        get_connection().send_messages([message()])


@pytest.mark.parametrize("failure", [500, TimeoutError("timed out")])
def test_fail_silently_counts_nothing(monkeypatch, failure):
    fake(monkeypatch, sends=[failure])
    assert get_connection(fail_silently=True).send_messages([message()]) == 0


@pytest.mark.parametrize(
    "setting", ["GMAIL_API_CLIENT_ID", "GMAIL_API_CLIENT_SECRET", "GMAIL_API_REFRESH_TOKEN"]
)
def test_missing_credential_is_improperly_configured(monkeypatch, settings, setting):
    fake(monkeypatch)
    setattr(settings, setting, "")
    with pytest.raises(ImproperlyConfigured) as excinfo:
        get_connection().send_messages([message()])
    assert setting in str(excinfo.value)


def test_every_request_uses_email_timeout(monkeypatch, settings):
    settings.EMAIL_TIMEOUT = 7
    google = fake(monkeypatch)
    get_connection().send_messages([message()])
    assert {timeout for _, timeout in google.requests} == {7}


def test_logs_hold_no_secret_address_or_body(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    fake(monkeypatch, tokens=("atoken-abc", "atoken-new"), sends=["ok", 401, "ok", 500])
    get_connection().send_messages([message()])
    get_connection().send_messages([message()])
    get_connection(fail_silently=True).send_messages([message()])
    for secret in (*SECRETS, ADDRESS, BODY_TEXT):
        assert secret not in caplog.text


# Feature 003's path with the Gmail backend selected.


@pytest.mark.django_db
def test_web_registration_confirmation_through_gmail(
    monkeypatch, settings, django_capture_on_commit_callbacks, current_cycle
):
    settings.EMAIL_ALLOWED_RECIPIENTS = [ADDRESS]
    google = fake(monkeypatch)
    data = _data()
    data["email"] = ADDRESS
    with django_capture_on_commit_callbacks(execute=True):
        lead = register_lead(data, source=ConsentSource.WEB_FORM).lead
    lead.refresh_from_db()
    assert lead.confirmation_sent_at is not None
    ((send_req, _),) = google.calls(SEND_URL)
    assert decoded(send_req)["To"] == ADDRESS


@pytest.mark.django_db
def test_gmail_failure_leaves_confirmation_pending(
    monkeypatch, settings, caplog, django_capture_on_commit_callbacks, current_cycle
):
    caplog.set_level(logging.DEBUG)
    settings.EMAIL_ALLOWED_RECIPIENTS = [ADDRESS]
    fake(monkeypatch, sends=[500])
    data = _data()
    data["email"] = ADDRESS
    with django_capture_on_commit_callbacks(execute=True):
        lead = register_lead(data, source=ConsentSource.WEB_FORM).lead
    lead.refresh_from_db()
    assert lead.confirmation_sent_at is None
    assert "confirmation failed" in caplog.text
    for secret in (*SECRETS, ADDRESS):
        assert secret not in caplog.text
