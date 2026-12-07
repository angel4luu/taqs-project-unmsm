"""Quick add: `POST /api/v1/registrations/` with a staff token (quickstart S3g, R4)."""

import pytest
from rest_framework.test import APIClient

from apps.leads.domain import ConsentSource, CreatedVia
from apps.leads.models import Lead, Prospect
from tests.contract.openapi import assert_matches_schema

pytestmark = [pytest.mark.django_db]

URL = "/api/v1/registrations/"


def payload(**overrides):
    """What the portal's quick-add form sends. A value of `...` removes the field."""
    data = {
        "first_name": "Rosa",
        "last_name": "Huamán",
        "email": "987111222@sin-correo.local",
        "phone": "987111222",
        "program": "mia",
        "channel": "whatsapp",
        "preferred_contact": "whatsapp",
        "message": "",
        "consent": True,
    }
    data.update(overrides)
    return {key: value for key, value in data.items() if value is not ...}


@pytest.fixture
def client(staff_client):
    return staff_client("personal", display_name="Mesa de admisión")


def post(client, data):
    response = client.post(URL, data, format="json")
    assert_matches_schema(response)
    return response


def test_s3g_staff_registers_without_turnstile(client):
    response = post(client, payload())

    assert response.status_code == 201
    lead = Lead.objects.get()
    assert response.json()["id"] == lead.public_id
    assert lead.created_via == CreatedVia.STAFF
    assert lead.created_by == client.user
    assert lead.prospect.consent_source == ConsentSource.STAFF
    assert lead.prospect.consent_at is not None
    assert lead.transitions.get().actor_label == "Mesa de admisión"


def test_placeholder_email_is_stored_as_null(client):
    post(client, payload())

    prospect = Prospect.objects.get()
    assert prospect.email_normalized is None
    assert prospect.phone_e164 == "+51987111222"


def test_a_real_email_is_kept(client):
    post(client, payload(email="rosa@example.test"))

    assert Prospect.objects.get().email_normalized == "rosa@example.test"


def test_consent_is_recorded_server_side_when_omitted(client):
    response = post(client, payload(consent=...))

    assert response.status_code == 201
    assert Prospect.objects.get().consent_source == ConsentSource.STAFF


def test_explicit_consent_false_is_rejected(client):
    response = post(client, payload(consent=False))

    assert response.status_code == 400
    assert "consent" in response.json()["error"]["details"]
    assert Lead.objects.count() == 0


@pytest.mark.parametrize("missing", ["channel", "phone"])
def test_channel_and_phone_are_required(client, missing):
    response = post(client, payload(**{missing: ...}))

    assert response.status_code == 400
    assert missing in response.json()["error"]["details"]


def test_an_invalid_phone_is_rejected_even_if_email_is_preferred(client):
    response = post(client, payload(phone="123", preferred_contact="email"))

    assert response.status_code == 400
    assert "phone" in response.json()["error"]["details"]


def test_a_match_with_an_open_lead_returns_the_existing_id(client):
    first = post(client, payload()).json()["id"]

    again = post(client, payload())

    assert again.status_code == 201
    assert again.json()["id"] == first
    lead = Lead.objects.get()
    assert list(lead.notes.values_list("body", flat=True)) == [
        "Se volvió a registrar vía registro manual"
    ]


@pytest.mark.parametrize("token", ["not-a-token", "Bearer"], ids=["invalid", "empty"])
def test_an_invalid_token_is_401_not_anonymous(token):
    anonymous = APIClient()
    anonymous.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    response = anonymous.post(URL, payload(turnstile_token="x"), format="json")

    assert_matches_schema(response)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert Lead.objects.count() == 0


def test_an_expired_token_is_401(staff_client):
    from datetime import timedelta

    from rest_framework_simplejwt.tokens import AccessToken

    user = staff_client("personal").user
    token = AccessToken.for_user(user)
    token.set_exp(lifetime=-timedelta(minutes=1))
    expired = APIClient()
    expired.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    assert expired.post(URL, payload(), format="json").status_code == 401


def test_a_user_without_a_role_cannot_quick_add(staff_client):
    from apps.accounts.tests.factories import UserFactory

    outsider = APIClient()
    outsider.force_authenticate(UserFactory())

    response = outsider.post(URL, payload(), format="json")

    assert response.status_code == 403
    assert Lead.objects.count() == 0
