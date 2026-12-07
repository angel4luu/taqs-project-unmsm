"""Staff operations are denied by default (FR-011, FR-013 role matrix)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from .factories import UserFactory

pytestmark = [pytest.mark.django_db, pytest.mark.urls("apps.accounts.tests.urls_probe")]

URL = "/api/probe/staff/"
SESSION_EXPIRED = "Tu sesión expiró. Vuelve a ingresar."


def get_with(api_client, token):
    return api_client.get(URL, HTTP_AUTHORIZATION=f"Bearer {token}")


def assert_not_authenticated(response):
    assert response.status_code == 401
    error = response.json()["error"]
    assert (error["code"], error["message"]) == ("not_authenticated", SESSION_EXPIRED)


def test_no_token_is_not_authenticated(api_client):
    assert_not_authenticated(api_client.get(URL))


@pytest.mark.parametrize("header", ["Bearer no-es-un-token", "Bearer", "Bearer a b"])
def test_malformed_token_is_not_authenticated(api_client, header):
    assert_not_authenticated(api_client.get(URL, HTTP_AUTHORIZATION=header))


def test_expired_token_is_not_authenticated(api_client):
    token = AccessToken.for_user(UserFactory(personal=True))
    token.set_exp(from_time=timezone.now() - timedelta(hours=9))

    assert_not_authenticated(get_with(api_client, token))


def test_deactivated_user_is_refused_before_the_token_expires(api_client):
    user = UserFactory(personal=True)
    token = AccessToken.for_user(user)
    assert get_with(api_client, token).status_code == 200

    user.is_active = False
    user.save(update_fields=["is_active"])

    assert_not_authenticated(get_with(api_client, token))


def test_user_without_a_role_is_denied(api_client):
    response = get_with(api_client, AccessToken.for_user(UserFactory()))

    assert response.status_code == 403
    error = response.json()["error"]
    assert error["code"] == "permission_denied"
    assert error["message"] == "No tienes permiso para realizar esta acción."


@pytest.mark.parametrize("role", ["personal", "director"])
def test_staff_roles_are_allowed(staff_client, role):
    response = staff_client(role).get(URL)

    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"


def test_superuser_is_allowed(api_client):
    token = AccessToken.for_user(UserFactory(is_superuser=True))

    assert get_with(api_client, token).status_code == 200


def test_refusals_are_not_cached_either(api_client):
    assert api_client.get(URL)["Cache-Control"] == "no-store"


def test_a_session_login_is_not_accepted(client):
    """The staff API takes bearer tokens only; admin sessions do not reach it (ADR-0010)."""
    client.force_login(UserFactory(director=True, is_staff=True))

    assert_not_authenticated(client.get(URL))
