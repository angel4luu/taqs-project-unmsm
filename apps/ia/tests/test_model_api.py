"""`GET /api/v1/ia/model/` (feature 002, Story 2, T028)."""

import copy

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.factories import UserFactory
from apps.ia.services import publish_model
from tests.contract.openapi import assert_matches_schema

pytestmark = pytest.mark.django_db

URL = "/api/v1/ia/model/"


def test_anonymous_is_refused(api_client, published_model):
    response = api_client.get(URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_signed_in_without_staff_role_is_refused(api_client, published_model):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(UserFactory())}")

    response = api_client.get(URL)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize("role", ["personal", "director"])
def test_returns_the_active_card_exactly(staff_client, role, published_model, frontend_card):
    response = staff_client(role).get(URL)

    assert response.status_code == 200
    assert response.json() == frontend_card
    assert_matches_schema(response)


def test_no_model_yet_is_a_spanish_503(staff_client):
    response = staff_client().get(URL)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_unavailable"
    assert_matches_schema(response)


def test_a_newer_publish_replaces_the_card(staff_client, published_model, frontend_card):
    newer = copy.deepcopy(frontend_card)
    newer["version"], newer["entrenado"] = "20261207-0900", "2026-12-07T09:00:00+00:00"
    publish_model(newer)

    assert staff_client().get(URL).json()["version"] == "20261207-0900"
