"""`POST /api/v1/auth/token/`, staff sign-in (quickstart S2)."""

import logging

import pytest
from django.contrib.auth.models import Group
from rest_framework_simplejwt.tokens import AccessToken

from tests.contract.openapi import assert_matches_schema

from .factories import UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/auth/token/"
PASSWORD = "test-password"  # UserFactory's default
INVALID_CREDENTIALS = "Usuario o contraseña incorrectos"
EIGHT_HOURS = 8 * 60 * 60


@pytest.fixture
def sign_in(api_client):
    def send(username, password=PASSWORD, **extra):
        data = {"username": username, "password": password}
        response = api_client.post(URL, data, format="json", **extra)
        assert_matches_schema(response)
        return response

    return send


@pytest.fixture
def personal(db):
    return UserFactory(
        personal=True, email="personal@posgrado.demo", display_name="Mesa de admisión"
    )


def assert_invalid_credentials(response):
    assert response.status_code == 401
    error = response.json()["error"]
    assert (error["code"], error["message"]) == ("invalid_credentials", INVALID_CREDENTIALS)
    assert "details" not in error


def assert_throttled(response):
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"
    assert int(response["Retry-After"]) > 0


def test_personal_receives_a_token_name_and_role(sign_in, personal):
    response = sign_in("personal@posgrado.demo")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access", "name", "role"}
    assert (body["name"], body["role"]) == ("Mesa de admisión", "personal")
    assert AccessToken(body["access"])["user_id"] == str(personal.pk)


@pytest.mark.parametrize("fields", [{"director": True}, {"is_superuser": True}])
def test_director_and_superuser_have_the_director_role(sign_in, fields):
    user = UserFactory(**fields)

    response = sign_in(user.email)

    assert response.status_code == 200
    assert response.json()["role"] == "director"


def test_email_is_matched_case_insensitively(sign_in, personal):
    response = sign_in("  Personal@POSGRADO.demo ")

    assert response.status_code == 200
    assert response.json()["role"] == "personal"


def test_sign_in_updates_the_last_login(sign_in, personal):
    sign_in(personal.email)

    personal.refresh_from_db()
    assert personal.last_login is not None


def test_every_refusal_looks_the_same(sign_in, personal):
    inactive = UserFactory(personal=True, is_active=False)
    no_role = UserFactory()
    no_role.groups.add(Group.objects.create(name="Otro"))
    attempts = [
        (personal.email, "otra-clave"),
        # Leading and trailing spaces are part of a password.
        (personal.email, f" {PASSWORD} "),
        ("nadie@posgrado.demo", PASSWORD),
        (inactive.email, PASSWORD),
        (no_role.email, PASSWORD),
    ]

    bodies = []
    for number, (username, password) in enumerate(attempts):
        # A different client each time, to stay under the per-IP limit.
        response = sign_in(username, password, REMOTE_ADDR=f"203.0.113.{number + 1}")
        assert_invalid_credentials(response)
        body = response.json()
        body["error"].pop("request_id")
        bodies.append(body)

    assert all(body == bodies[0] for body in bodies)
    no_role.refresh_from_db()
    assert no_role.last_login is None


@pytest.mark.parametrize(
    ("data", "fields"),
    [
        ({}, {"username", "password"}),
        ({"username": "", "password": ""}, {"username", "password"}),
        ({"username": "personal@posgrado.demo"}, {"password"}),
    ],
)
def test_missing_fields_are_a_validation_error(api_client, data, fields):
    response = api_client.post(URL, data, format="json")

    assert_matches_schema(response)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert set(error["details"]) == fields


def test_a_body_that_is_not_an_object_is_rejected(api_client):
    response = api_client.post(URL, ["no", "es", "un", "objeto"], format="json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_a_stale_authorization_header_does_not_block_sign_in(sign_in, personal):
    response = sign_in(personal.email, HTTP_AUTHORIZATION="Bearer caducado")

    assert response.status_code == 200


def test_the_token_expires_8_hours_after_issue(sign_in, personal):
    token = AccessToken(sign_in(personal.email).json()["access"])

    assert token["exp"] - token["iat"] == EIGHT_HOURS


@pytest.mark.parametrize("path", ["refresh/", "verify/"])
def test_there_is_no_refresh_endpoint(api_client, path):
    response = api_client.post(f"{URL}{path}", {"refresh": "x"}, format="json")

    assert response.status_code == 404


def test_sixth_attempt_in_a_minute_from_one_ip_is_throttled(sign_in, personal):
    ip = {"REMOTE_ADDR": "203.0.113.30"}
    statuses = [sign_in(personal.email, "mala", **ip).status_code for _ in range(5)]
    assert statuses == [401] * 5

    assert_throttled(sign_in(personal.email, **ip))
    # The limit is per client.
    assert sign_in(personal.email, REMOTE_ADDR="203.0.113.31").status_code == 200


def test_eleventh_attempt_in_an_hour_for_one_account_is_throttled(sign_in, personal):
    # Ten different clients, and the account written in two ways.
    for number in range(10):
        username = personal.email.upper() if number % 2 else personal.email
        response = sign_in(username, "mala", REMOTE_ADDR=f"198.51.100.{number + 1}")
        assert response.status_code == 401

    assert_throttled(sign_in(personal.email, REMOTE_ADDR="198.51.100.200"))
    # The limit is per account.
    other = UserFactory(personal=True)
    assert sign_in(other.email, REMOTE_ADDR="198.51.100.201").status_code == 200


def test_default_login_throttle_rates(settings):
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

    assert (rates["login"], rates["login_account"]) == ("5/min", "10/hour")


def test_logs_contain_no_credentials_or_personal_data(sign_in, personal, caplog):
    with caplog.at_level(logging.DEBUG):
        assert sign_in(personal.email).status_code == 200
        assert sign_in(personal.email, "clave-secreta-mala").status_code == 401

    assert any(record.name == "apps.access" for record in caplog.records)
    logged = "\n".join(f"{record.getMessage()} {record.__dict__!r}" for record in caplog.records)
    for secret in (personal.email, personal.display_name, PASSWORD, "clave-secreta-mala"):
        assert secret not in logged
