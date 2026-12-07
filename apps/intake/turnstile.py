"""Cloudflare Turnstile bot check, behind a swappable verifier (ADR-0006, R12).

A verifier is a callable `(token, remote_ip) -> bool`. It fails closed: anything other than an
explicit success is False.
"""

import json
import logging
from collections.abc import Callable
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings
from django.utils.module_loading import import_string

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT_SECONDS = 3

logger = logging.getLogger("apps.intake.turnstile")


def verify(token: str, remote_ip: str) -> bool:
    if not token:
        return False
    body = urlencode(
        {"secret": settings.TURNSTILE_SECRET_KEY, "response": token, "remoteip": remote_ip}
    ).encode()
    try:
        with urlopen(SITEVERIFY_URL, data=body, timeout=TIMEOUT_SECONDS) as response:
            result = json.load(response)
    except (OSError, HTTPException, ValueError) as error:
        # Only the error type: the message could repeat what was sent.
        logger.warning("Turnstile verification unavailable", extra={"error": type(error).__name__})
        return False
    return isinstance(result, dict) and result.get("success") is True


class FakeVerifier:
    """For tests: accepts any non-empty token except "fail", without calling Cloudflare."""

    def __call__(self, token: str, remote_ip: str) -> bool:
        return bool(token) and token != "fail"


def demo_bypass(token: str, remote_ip: str) -> bool:
    """Demo staging only (feature 005): accepts every request. Throttling still applies."""
    return True


def get_verifier() -> Callable[[str, str], bool]:
    """The verifier named by `settings.TURNSTILE_VERIFIER` (a function or a class).

    On a demo environment with `TURNSTILE_DEMO_BYPASS`, the bot check is skipped instead.
    """
    if settings.TURNSTILE_DEMO_BYPASS and settings.DEMO_ENVIRONMENT:
        return demo_bypass
    target = import_string(settings.TURNSTILE_VERIFIER)
    return target() if isinstance(target, type) else target
