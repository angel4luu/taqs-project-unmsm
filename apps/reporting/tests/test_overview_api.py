"""`GET /api/v1/reports/overview/` (feature 002, Story 2, T031)."""

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.factories import UserFactory
from apps.reporting.tests.factories import lead_in
from tests.contract.openapi import assert_matches_schema

pytestmark = pytest.mark.django_db

URL = "/api/v1/reports/overview/"


def test_anonymous_is_refused(api_client):
    response = api_client.get(URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_signed_in_without_staff_role_is_refused(api_client):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(UserFactory())}")

    response = api_client.get(URL)

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["personal", "director"])
def test_works_for_both_roles_without_a_model(staff_client, role, current_cycle):
    lead_in(current_cycle)

    response = staff_client(role).get(URL)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"historico", "proyeccion"}
    assert body["historico"][0]["proceso"] == current_cycle.code
    assert body["proyeccion"]["proceso"] == current_cycle.code
    assert body["proyeccion"]["interesados_esperados_al_cierre"] is None
    assert_matches_schema(response)


def test_fixed_number_of_queries(staff_client, current_cycle, django_assert_max_num_queries):
    for _ in range(5):
        lead_in(current_cycle)
    client = staff_client()

    # JWT user and groups, history, current cycle, its leads, earlier cycles' lead dates.
    with django_assert_max_num_queries(7):
        assert client.get(URL).status_code == 200
