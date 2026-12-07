"""Cloudflare Turnstile adapter: fails closed and logs nothing sensitive (R12)."""

import io
import json
import logging
from urllib.error import URLError
from urllib.parse import parse_qs

import pytest

from apps.intake import turnstile

TOKEN = "token-secreto-del-widget"
REMOTE_IP = "203.0.113.7"


@pytest.fixture
def cloudflare(monkeypatch, settings):
    """Replaces the HTTP call. Set `.reply` to bytes, or to an exception to raise."""

    class Stub:
        reply = b'{"success": true}'
        calls: list = []

        def __call__(self, url, data=None, timeout=None):
            self.calls.append({"url": url, "data": parse_qs(data.decode()), "timeout": timeout})
            if isinstance(self.reply, Exception):
                raise self.reply
            return io.BytesIO(self.reply)

    stub = Stub()
    stub.calls = []
    settings.TURNSTILE_SECRET_KEY = "secreto-del-servidor"
    monkeypatch.setattr(turnstile, "urlopen", stub)
    return stub


def test_success(cloudflare):
    assert turnstile.verify(TOKEN, REMOTE_IP) is True
    assert cloudflare.calls == [
        {
            "url": "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            "data": {
                "secret": ["secreto-del-servidor"],
                "response": [TOKEN],
                "remoteip": [REMOTE_IP],
            },
            "timeout": 3,
        }
    ]


@pytest.mark.parametrize(
    "payload",
    [
        {"success": False, "error-codes": ["invalid-input-response"]},
        {},
        {"success": "true"},
        [],
    ],
)
def test_anything_but_an_explicit_success_is_a_failure(cloudflare, payload):
    cloudflare.reply = json.dumps(payload).encode()

    assert turnstile.verify(TOKEN, REMOTE_IP) is False


def test_empty_token_fails_without_calling_cloudflare(cloudflare):
    assert turnstile.verify("", REMOTE_IP) is False
    assert cloudflare.calls == []


@pytest.mark.parametrize(
    "failure",
    [
        URLError("unreachable"),
        TimeoutError("timed out"),
        ConnectionResetError(),
        b"<html>not json</html>",
    ],
    ids=["network", "timeout", "reset", "bad-body"],
)
def test_unreachable_service_fails_closed_with_a_clean_warning(cloudflare, caplog, failure):
    cloudflare.reply = failure

    with caplog.at_level(logging.DEBUG):
        assert turnstile.verify(TOKEN, REMOTE_IP) is False

    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    logged = json.dumps([r.__dict__ for r in caplog.records], default=str)
    for secret in (TOKEN, REMOTE_IP, "secreto-del-servidor"):
        assert secret not in logged


def test_the_default_verifier_is_cloudflare(settings):
    settings.TURNSTILE_VERIFIER = "apps.intake.turnstile.verify"

    assert turnstile.get_verifier() is turnstile.verify


def test_the_setting_swaps_in_the_fake(fake_turnstile):
    verifier = turnstile.get_verifier()

    assert isinstance(verifier, turnstile.FakeVerifier)
    assert verifier("cualquier-token", REMOTE_IP) is True
    assert verifier("fail", REMOTE_IP) is False
    assert verifier("", REMOTE_IP) is False


# Demo bypass (feature 005): the deployed frontend has no widget yet.


def test_demo_bypass_accepts_without_a_token(settings, fake_turnstile):
    settings.TURNSTILE_DEMO_BYPASS = True
    settings.DEMO_ENVIRONMENT = True
    verifier = turnstile.get_verifier()

    assert verifier is turnstile.demo_bypass
    assert verifier("", REMOTE_IP) is True


def test_demo_bypass_is_ignored_outside_a_demo_environment(settings, fake_turnstile):
    settings.TURNSTILE_DEMO_BYPASS = True
    settings.DEMO_ENVIRONMENT = False
    verifier = turnstile.get_verifier()

    assert isinstance(verifier, turnstile.FakeVerifier)
    assert verifier("", REMOTE_IP) is False


def test_demo_bypass_is_off_by_default(settings):
    assert settings.TURNSTILE_DEMO_BYPASS is False
