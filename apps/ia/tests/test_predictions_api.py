"""`GET /api/v1/ia/predictions/` (feature 002, Story 1, T021)."""

import logging

import pytest

from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import AdmissionCycle
from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.leads import services as lead_services
from apps.leads.domain import LossReason, NoteKind, Stage
from apps.leads.tests.factories import LeadFactory, ProspectFactory
from tests.contract.openapi import assert_matches_schema

pytestmark = pytest.mark.django_db

URL = "/api/v1/ia/predictions/"


def test_anonymous_is_refused(api_client, published_model):
    response = api_client.get(URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_signed_in_without_staff_role_is_refused(api_client, published_model):
    from rest_framework_simplejwt.tokens import AccessToken

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(UserFactory())}")

    response = api_client.get(URL)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize("role", ["personal", "director"])
def test_both_staff_roles_get_predictions(staff_client, role, published_model, current_cycle):
    lead = LeadFactory()

    response = staff_client(role).get(URL)

    assert response.status_code == 200
    assert set(response.json()) == {"pronostico", "leads"}
    assert list(response.json()["leads"]) == [lead.public_id]
    assert_matches_schema(response)


def test_no_model_yet_is_a_spanish_503(staff_client, current_cycle):
    response = staff_client().get(URL)

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "model_unavailable"
    assert error["message"] == "El modelo de predicción aún no está disponible."
    assert_matches_schema(response)


def test_only_current_cycle_leads_with_closed_shortcuts(staff_client, published_model):
    open_lead = LeadFactory(stage=Stage.CONTACTED)
    applied = LeadFactory(stage=Stage.ENROLLED)
    lost = LeadFactory(stage=Stage.LOST, loss_reason=LossReason.COST)
    LeadFactory(cycle=AdmissionCycleFactory())

    body = staff_client().get(URL).json()

    leads = body["leads"]
    assert set(leads) == {open_lead.public_id, applied.public_id, lost.public_id}
    assert leads[applied.public_id] == {"probabilidad": 1, "nivel": "postuló", "factores": []}
    assert leads[lost.public_id] == {"probabilidad": 0, "nivel": "cerrado", "factores": []}
    assert leads[open_lead.public_id]["nivel"] in {"alta", "media", "baja"}
    assert "provisional" in leads[open_lead.public_id]
    assert len(leads[open_lead.public_id]["factores"]) <= 4
    forecast = body["pronostico"]
    assert forecast["interesados"] == 3
    assert forecast["postulantes_actuales"] == 1
    assert forecast["abiertos"] == 1


def test_no_current_cycle_returns_zeros(staff_client, published_model):
    AdmissionCycle.objects.update(is_current=False)

    body = staff_client().get(URL).json()

    assert body["leads"] == {}
    assert body["pronostico"]["interesados"] == 0


def test_a_new_contact_note_changes_the_prediction(staff_client, published_model):
    client = staff_client()
    lead = LeadFactory(stage=Stage.CONTACTED)
    before = client.get(URL).json()["leads"][lead.public_id]

    lead_services.add_note(lead.public_id, NoteKind.WHATSAPP, "Conversamos.", actor=client.user)
    after = client.get(URL).json()["leads"][lead.public_id]

    assert after != before


def test_no_personal_data_in_logs(staff_client, published_model, caplog):
    LeadFactory(prospect=ProspectFactory(first_name="Zoila", email_normalized="zoila@example.test"))

    with caplog.at_level(logging.DEBUG):
        staff_client().get(URL)

    assert "Zoila" not in caplog.text
    assert "zoila@example.test" not in caplog.text
