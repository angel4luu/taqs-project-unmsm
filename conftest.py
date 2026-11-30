"""Fixtures shared by every app's tests."""

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.factories import UserFactory
from apps.catalog.selectors import get_current_cycle

FAKE_TURNSTILE = "apps.intake.turnstile.FakeVerifier"


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def staff_client(db):
    """`staff_client("director")` → an API client holding that user's JWT (`client.user`)."""

    def make(role="personal", **user_fields):
        user = UserFactory(**{role: True}, **user_fields)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
        client.user = user
        return client

    return make


@pytest.fixture
def current_cycle(db):
    """The seeded current admission cycle."""
    return get_current_cycle()


@pytest.fixture
def fake_turnstile(settings):
    """Accepts any non-empty token except "fail", without calling Cloudflare."""
    settings.TURNSTILE_VERIFIER = FAKE_TURNSTILE
    return FAKE_TURNSTILE
