"""`POST /api/v1/registrations/`, anonymous public form (quickstart S1–S1g)."""

import logging

import pytest

from apps.catalog.models import Program
from apps.intake import turnstile
from apps.leads.domain import ConsentSource
from apps.leads.models import FollowUpNote, Lead, Prospect
from tests.contract.openapi import assert_matches_schema

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("fake_turnstile")]

URL = "/api/v1/registrations/"
THANKS = "¡Gracias! Te contactaremos pronto."
INVALID_PHONE = "Celular de 9 dígitos que empiece con 9"
INVALID_PROGRAM = "Elige un programa o la opción de orientación"
CONSENT_REQUIRED = "Debes aceptar el tratamiento de tus datos personales."
CAPTCHA_FAILED = "No pudimos verificar que no eres un robot. Intenta de nuevo."


def payload(**overrides):
    """The S1 request. A value of `...` removes the field."""
    data = {
        "first_name": "María",
        "last_name": "Quispe",
        "email": "maria@example.com",
        "phone": "987654321",
        "program": "mia",
        "channel": "instagram",
        "preferred_contact": "whatsapp",
        "message": "Hola",
        "consent": True,
        "promo_opt_in": False,
        "turnstile_token": "XXXX.DUMMY.TOKEN.XXXX",
    }
    data.update(overrides)
    return {key: value for key, value in data.items() if value is not ...}


@pytest.fixture
def post(api_client):
    def send(data, **extra):
        response = api_client.post(URL, data, format="json", **extra)
        assert_matches_schema(response)
        return response

    return send


@pytest.fixture
def no_throttle(settings):
    """For tests that send more requests than the public limits allow."""
    rates = dict.fromkeys(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "1000/min")
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}


def assert_nothing_stored():
    assert Prospect.objects.count() == 0
    assert Lead.objects.count() == 0


def assert_field_error(response, field, message):
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][field] == [message]
    assert_nothing_stored()


def test_s1_registration_is_accepted(post):
    response = post(payload())

    assert response.status_code == 201
    lead = Lead.objects.get()
    assert response.json() == {"id": lead.public_id, "message": THANKS}
    assert lead.channel == "instagram"
    assert lead.program.code == "mia"
    assert lead.prospect.phone_e164 == "+51987654321"
    assert lead.prospect.consent_source == ConsentSource.WEB_FORM


def test_s1a_same_request_returns_the_same_id(post):
    first = post(payload())

    again = post(payload())

    assert again.status_code == 201
    assert again.json() == first.json()
    assert Lead.objects.count() == 1
    assert FollowUpNote.objects.get().body == "Se volvió a registrar vía formulario web"


@pytest.mark.parametrize("consent", [False, None, "quizás", ...])
def test_s1b_consent_is_required(post, consent):
    assert_field_error(post(payload(consent=consent)), "consent", CONSENT_REQUIRED)


@pytest.mark.parametrize("token", ["fail", "", ...])
def test_s1c_bot_check_failure_stores_nothing(post, token):
    response = post(payload(turnstile_token=token))

    assert response.status_code == 400
    error = response.json()["error"]
    assert (error["code"], error["message"]) == ("captcha_failed", CAPTCHA_FAILED)
    assert_nothing_stored()


def test_the_verifier_receives_the_token_and_the_client_ip(post, monkeypatch):
    seen = []

    def reject(self, token, remote_ip):
        seen.append((token, remote_ip))
        return False

    monkeypatch.setattr(turnstile.FakeVerifier, "__call__", reject)

    response = post(payload(), HTTP_X_FORWARDED_FOR="198.51.100.9, 203.0.113.7")

    assert response.status_code == 400
    # One trusted proxy (NUM_PROXIES = 1), so the last address is the client's.
    assert seen == [("XXXX.DUMMY.TOKEN.XXXX", "203.0.113.7")]


def test_invalid_data_is_reported_before_the_bot_check(post):
    response = post(payload(email="", turnstile_token="fail"))

    assert_field_error(response, "email", "Revisa tu correo")


def test_s1d_orientation_is_stored_without_a_program(post):
    response = post(payload(program="orientacion"))

    assert response.status_code == 201
    assert Lead.objects.get().program is None


@pytest.mark.parametrize("phone", ["", ...])
def test_s1e_email_contact_does_not_need_a_phone(post, phone):
    response = post(payload(preferred_contact="email", phone=phone))

    assert response.status_code == 201
    assert Prospect.objects.get().phone_e164 is None


@pytest.mark.parametrize("preferred_contact", ["whatsapp", "phone", "", ...])
@pytest.mark.parametrize("phone", ["12345", "", ...])
def test_s1f_phone_is_required_unless_email_is_preferred(post, preferred_contact, phone):
    response = post(payload(preferred_contact=preferred_contact, phone=phone))

    assert_field_error(response, "phone", INVALID_PHONE)


def test_an_invalid_phone_is_rejected_even_with_email_contact(post):
    response = post(payload(preferred_contact="email", phone="12345"))

    assert_field_error(response, "phone", INVALID_PHONE)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("email", ..., "Revisa tu correo"),
        ("email", "", "Revisa tu correo"),
        ("email", None, "Revisa tu correo"),
        ("email", "maria@", "Revisa tu correo"),
        ("email", "a" * 250 + "@example.com", "Revisa tu correo"),
        ("first_name", ..., "Escribe tus nombres"),
        ("first_name", "", "Escribe tus nombres"),
        ("first_name", "  A  ", "Escribe tus nombres"),
        ("first_name", "A" * 101, "Escribe tus nombres"),
        ("last_name", ..., "Escribe tus apellidos"),
        ("last_name", "B", "Escribe tus apellidos"),
        ("last_name", "B" * 101, "Escribe tus apellidos"),
        ("message", "x" * 501, "El mensaje no puede superar 500 caracteres"),
        ("channel", "radio", "Canal no válido"),
        ("channel", None, "Canal no válido"),
        ("program", ..., INVALID_PROGRAM),
        ("program", "", INVALID_PROGRAM),
        ("program", "xyz", INVALID_PROGRAM),
    ],
)
def test_invalid_fields_are_rejected(post, field, value, message):
    assert_field_error(post(payload(**{field: value})), field, message)


def test_inactive_program_is_rejected(post):
    Program.objects.filter(code="mia").update(active=False)

    assert_field_error(post(payload()), "program", INVALID_PROGRAM)


@pytest.mark.parametrize("field", ["utm_source", "utm_medium", "utm_campaign"])
def test_utm_fields_are_limited(post, field):
    response = post(payload(**{field: "x" * 101}))

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]


def test_unknown_contact_method_is_rejected(post):
    response = post(payload(preferred_contact="fax"))

    assert response.status_code == 400
    assert "preferred_contact" in response.json()["error"]["details"]


def test_every_field_error_is_reported_at_once(post):
    response = post({"preferred_contact": "whatsapp"})

    assert set(response.json()["error"]["details"]) == {
        "first_name",
        "last_name",
        "email",
        "phone",
        "program",
        "consent",
    }


def test_a_body_that_is_not_an_object_is_rejected(post):
    response = post(["no", "es", "un", "objeto"])

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert_nothing_stored()


def test_values_at_the_limits_are_accepted(post):
    response = post(payload(first_name="Al", last_name="B" * 100, message="x" * 500))

    assert response.status_code == 201


def test_body_over_10_kb_is_rejected(api_client):
    response = api_client.post(URL, payload(extra="x" * 10240), format="json")

    assert response.status_code == 400
    assert response.json()["error"]["message"] == "La solicitud es demasiado grande."
    assert_nothing_stored()


@pytest.mark.parametrize("channel", ["", ...])
def test_missing_channel_is_stored_as_web(post, channel):
    response = post(payload(channel=channel))

    assert response.status_code == 201
    assert Lead.objects.get().channel == "web"


def test_optional_fields_can_be_omitted(post):
    response = post(
        payload(channel=..., preferred_contact=..., message=..., promo_opt_in=...),
    )

    assert response.status_code == 201
    lead = Lead.objects.get()
    assert (lead.preferred_contact, lead.message) == ("whatsapp", "")
    assert lead.prospect.promo_opt_in is False


def test_an_invalid_token_is_not_treated_as_anonymous(post):
    response = post(payload(), HTTP_AUTHORIZATION="Bearer no-es-un-token")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert_nothing_stored()


def assert_throttled(response):
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"
    assert int(response["Retry-After"]) > 0


def test_s1g_fourth_request_in_a_minute_is_throttled(post):
    ip = {"REMOTE_ADDR": "203.0.113.20"}
    assert [post(payload(), **ip).status_code for _ in range(3)] == [201, 201, 201]

    assert_throttled(post(payload(), **ip))
    # The limit is per client.
    assert post(payload(), REMOTE_ADDR="203.0.113.21").status_code == 201


def test_eleventh_request_in_an_hour_is_throttled(post, settings):
    rates = {**settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], "registration_burst": "100/min"}
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}
    assert [post(payload()).status_code for _ in range(10)] == [201] * 10

    assert_throttled(post(payload()))


def test_default_throttle_rates(settings):
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    assert {scope: rate for scope, rate in rates.items() if scope.startswith("registration")} == {
        "registration_burst": "3/min",
        "registration_sustained": "10/hour",
        "registration_staff": "120/min",
    }


def test_authenticated_requests_use_the_staff_limit(staff_client):
    client = staff_client("personal")

    statuses = [client.post(URL, payload(), format="json").status_code for _ in range(5)]

    assert statuses == [201] * 5


@pytest.mark.usefixtures("no_throttle")
def test_responses_and_logs_contain_no_personal_data(post, caplog):
    secrets = ["Zoraida", "Huallpamayta", "zoraida@example.com", "956123478", "consulta privada"]
    data = payload(
        first_name=secrets[0],
        last_name=secrets[1],
        email=secrets[2],
        phone=secrets[3],
        message=secrets[4],
    )

    with caplog.at_level(logging.DEBUG):
        responses = [
            post(data),
            post(data),
            post({**data, "consent": False}),
            post({**data, "turnstile_token": "fail"}),
            post({**data, "phone": "12345"}),
        ]

    assert [r.status_code for r in responses] == [201, 201, 400, 400, 400]
    assert caplog.records
    logged = "\n".join(repr(record.__dict__) for record in caplog.records)
    for secret in secrets:
        assert secret not in logged
        assert all(secret not in r.content.decode() for r in responses)


@pytest.mark.parametrize("outcome", ["new", "duplicate"])
def test_s1_logs_no_name_email_or_phone(post, caplog, outcome):
    """FR-027, with every logger at DEBUG (T044)."""
    data = payload()
    if outcome == "duplicate":
        post(data)

    with caplog.at_level(logging.DEBUG):
        assert post(data).status_code == 201

    assert any(record.name == "apps.access" for record in caplog.records)
    logged = "\n".join(f"{record.getMessage()} {record.__dict__!r}" for record in caplog.records)
    for personal in ("María", "Quispe", "maria@example.com", "987654321"):
        assert personal not in logged


def test_demo_bypass_accepts_a_registration_without_a_token(post, settings):
    settings.TURNSTILE_DEMO_BYPASS = True
    settings.DEMO_ENVIRONMENT = True
    data = payload()
    del data["turnstile_token"]

    response = post(data)

    assert response.status_code == 201
    assert Lead.objects.count() == 1


def test_demo_bypass_needs_a_demo_environment(post, settings):
    settings.TURNSTILE_DEMO_BYPASS = True
    settings.DEMO_ENVIRONMENT = False

    response = post(payload(turnstile_token=""))

    assert response.status_code == 400
    assert_nothing_stored()
