"""Every staff operation refuses bad tokens, and every error body is the contract's envelope.

(a) SC-008: each staff path and method of `contracts/openapi.yaml` answers 401
`not_authenticated` to a missing, malformed or expired token and to a deactivated user's token,
and 403 `permission_denied` to a user without a staff role.
(b) S5: one error of each status (400, 401, 404, 409, 429) matches `ErrorEnvelope`, and its
`request_id` equals the `X-Request-ID` response header.
"""

from datetime import timedelta

import jsonschema
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.factories import UserFactory
from apps.leads.domain import Stage
from apps.leads.tests.factories import LeadFactory, StageTransitionFactory
from tests.contract.openapi import assert_matches_schema
from tests.contract.test_schema_includes_contract import CONTRACT

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fake_turnstile")]

ERROR_ENVELOPE = CONTRACT["components"]["schemas"]["ErrorEnvelope"]
API_PREFIX = "/api/v1"
METHODS = {"get", "post", "put", "patch", "delete"}
# Every request body is valid, so that only the credentials decide the answer.
STAFF_BODIES = {
    ("get", "/leads/"): None,
    ("patch", "/leads/{id}/"): {"follow_up_at": "2027-01-20T14:00:00Z"},
    ("post", "/leads/{id}/stage/"): {"stage": "contacted", "loss_reason": ""},
    ("post", "/leads/{id}/notes/"): {"kind": "call", "body": "Se envió el brochure."},
}


def staff_operations():
    """The (method, path) pairs of the contract that require a bearer token.

    An empty requirement (`{}`) makes an operation anonymous, or the token optional.
    """
    default_security = CONTRACT.get("security", [])
    found = []
    for path, item in CONTRACT["paths"].items():
        if not path.startswith(API_PREFIX):
            continue
        for method in sorted(METHODS & set(item)):
            security = item[method].get("security", default_security)
            if security and all(security):
                found.append((method, path.removeprefix(API_PREFIX)))
    return found


def test_the_sweep_covers_every_staff_operation_of_the_contract():
    assert sorted(staff_operations()) == sorted(STAFF_BODIES)


@pytest.fixture
def lead(current_cycle):
    lead = LeadFactory(cycle=current_cycle)
    StageTransitionFactory(lead=lead, to_stage=Stage.NEW)
    return lead


def call(client, method, path, lead, **extra):
    url = API_PREFIX + path.replace("{id}", lead.public_id)
    body = STAFF_BODIES[(method, path)]
    return getattr(client, method)(url, body, format="json", **extra)


def expired_token():
    token = AccessToken.for_user(UserFactory(personal=True))
    token.set_exp(from_time=timezone.now() - timedelta(hours=9))
    return str(token)


def deactivated_users_token():
    user = UserFactory(personal=True)
    token = str(AccessToken.for_user(user))
    user.is_active = False
    user.save(update_fields=["is_active"])
    return token


CREDENTIALS = {
    "no token": lambda: None,
    "malformed token": lambda: "Bearer no-es-un-token",
    "expired token": lambda: f"Bearer {expired_token()}",
    "deactivated user": lambda: f"Bearer {deactivated_users_token()}",
}


def assert_error(response, status, code):
    """The body is the contract's envelope, and it carries the response's request ID."""
    assert response.status_code == status
    body = response.json()
    jsonschema.validate(body, ERROR_ENVELOPE)
    assert body["error"]["code"] == code
    assert body["error"]["request_id"] == response["X-Request-ID"]


@pytest.mark.parametrize("credentials", CREDENTIALS)
@pytest.mark.parametrize(("method", "path"), sorted(STAFF_BODIES))
def test_bad_credentials_are_not_authenticated(api_client, lead, method, path, credentials):
    header = CREDENTIALS[credentials]()
    extra = {"HTTP_AUTHORIZATION": header} if header else {}

    response = call(api_client, method, path, lead, **extra)

    assert_error(response, 401, "not_authenticated")
    assert_matches_schema(response)


@pytest.mark.parametrize(("method", "path"), sorted(STAFF_BODIES))
def test_user_without_a_role_is_denied(api_client, lead, method, path):
    token = AccessToken.for_user(UserFactory())

    response = call(api_client, method, path, lead, HTTP_AUTHORIZATION=f"Bearer {token}")

    assert_error(response, 403, "permission_denied")


@pytest.mark.parametrize(("method", "path"), sorted(STAFF_BODIES))
def test_a_staff_user_gets_through(staff_client, lead, method, path):
    """The control case: the same requests succeed with a valid staff token."""
    assert call(staff_client("personal"), method, path, lead).status_code in (200, 201)


# (b) One error per status, each from a different endpoint where the contract allows it.


@pytest.fixture
def staff(staff_client):
    return staff_client("personal")


def registration(**overrides):
    return {
        "first_name": "María",
        "last_name": "Quispe",
        "email": "maria@example.com",
        "phone": "987654321",
        "program": "mia",
        "channel": "instagram",
        "preferred_contact": "whatsapp",
        "consent": True,
        "turnstile_token": "XXXX.DUMMY.TOKEN.XXXX",
        **overrides,
    }


def test_400_on_registration(api_client):
    response = api_client.post("/api/v1/registrations/", registration(consent=False), format="json")

    assert_error(response, 400, "validation_error")
    assert "consent" in response.json()["error"]["details"]
    assert_matches_schema(response)


def test_400_on_a_note(staff, lead):
    response = staff.post(
        f"/api/v1/leads/{lead.public_id}/notes/", {"kind": "call", "body": ""}, format="json"
    )

    assert_error(response, 400, "validation_error")
    assert_matches_schema(response)


def test_401_on_sign_in(api_client):
    user = UserFactory(personal=True)

    response = api_client.post(
        "/api/v1/auth/token/", {"username": user.email, "password": "incorrecta"}, format="json"
    )

    assert_error(response, 401, "invalid_credentials")
    assert_matches_schema(response)


def test_401_on_the_list(api_client):
    response = api_client.get("/api/v1/leads/")

    assert_error(response, 401, "not_authenticated")
    assert_matches_schema(response)


def test_404_on_an_unknown_lead(staff):
    response = staff.patch("/api/v1/leads/PG-ZZZZZZ/", {"follow_up_at": None}, format="json")

    assert_error(response, 404, "not_found")
    assert_matches_schema(response)


def test_404_on_an_unknown_cycle(staff):
    response = staff.get("/api/v1/leads/", {"cycle": "1999-I"})

    assert_error(response, 404, "not_found")
    assert_matches_schema(response)


def test_409_on_a_forbidden_move(staff, lead):
    response = staff.post(
        f"/api/v1/leads/{lead.public_id}/stage/", {"stage": "admitted"}, format="json"
    )

    assert_error(response, 409, "invalid_transition")
    assert_matches_schema(response)


def test_429_on_registration():
    client = APIClient(REMOTE_ADDR="203.0.113.40")
    for _ in range(3):
        client.post("/api/v1/registrations/", registration(), format="json")

    response = client.post("/api/v1/registrations/", registration(), format="json")

    assert_error(response, 429, "throttled")
    assert int(response["Retry-After"]) > 0
    assert_matches_schema(response)


def test_429_on_sign_in():
    client = APIClient(REMOTE_ADDR="203.0.113.41")
    body = {"username": "nadie@example.test", "password": "incorrecta"}
    for _ in range(5):
        client.post("/api/v1/auth/token/", body, format="json")

    response = client.post("/api/v1/auth/token/", body, format="json")

    assert_error(response, 429, "throttled")
    assert_matches_schema(response)


def test_a_client_request_id_is_echoed_in_the_body(staff, lead):
    response = staff.post(
        f"/api/v1/leads/{lead.public_id}/stage/",
        {"stage": "admitted"},
        format="json",
        HTTP_X_REQUEST_ID="sweep-req-0001",
    )

    assert_error(response, 409, "invalid_transition")
    assert response.json()["error"]["request_id"] == "sweep-req-0001"
