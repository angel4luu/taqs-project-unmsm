"""Error envelope: one row per R13 mapping."""

import logging

import pytest

from .urls_probe import PERSONAL_DATA

pytestmark = pytest.mark.urls("apps.core.tests.urls_probe")

SESSION_EXPIRED = "Tu sesión expiró. Vuelve a ingresar."


def assert_envelope(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) <= {"code", "message", "details", "request_id"}
    assert error["code"] == code
    assert error["message"]
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error


@pytest.mark.parametrize(
    ("kind", "status", "code", "message"),
    [
        ("not-authenticated", 401, "not_authenticated", SESSION_EXPIRED),
        ("authentication-failed", 401, "not_authenticated", SESSION_EXPIRED),
        ("invalid-token", 401, "not_authenticated", SESSION_EXPIRED),
        ("permission-denied", 403, "permission_denied", None),
        ("not-found", 404, "not_found", "No encontramos el interesado."),
        ("http404", 404, "not_found", "No encontramos el interesado."),
        (
            "invalid-transition",
            409,
            "invalid_transition",
            "No se puede mover de «Nuevo» a «Inscrito».",
        ),
        (
            "captcha",
            400,
            "captcha_failed",
            "No pudimos verificar que no eres un robot. Intenta de nuevo.",
        ),
        ("unavailable", 503, "service_unavailable", "El asistente no está disponible por ahora."),
        (
            "model-unavailable",
            503,
            "model_unavailable",
            "El modelo de predicción aún no está disponible.",
        ),
    ],
)
def test_error_row(client, kind, status, code, message):
    response = client.get(f"/api/probe/raise/{kind}/")

    error = assert_envelope(response, status, code)
    assert "details" not in error
    if message:
        assert error["message"] == message


def test_validation_error_has_field_details(client):
    response = client.get("/api/probe/raise/validation/")

    error = assert_envelope(response, 400, "validation_error")
    assert error["message"] == "Algunos datos no son válidos."
    assert error["details"] == {"email": ["Revisa tu correo"]}


def test_validation_error_without_field_uses_its_message(client):
    response = client.get("/api/probe/raise/validation-message/")

    error = assert_envelope(response, 400, "validation_error")
    assert error["message"] == "Indica el motivo de no conversión"
    assert error["details"] == {"non_field_errors": ["Indica el motivo de no conversión"]}


def test_django_validation_error_is_a_validation_error(client):
    response = client.get("/api/probe/raise/django-validation/")

    error = assert_envelope(response, 400, "validation_error")
    assert error["details"] == {"body": ["Escribe una nota."]}


def test_throttled_sets_retry_after(client):
    response = client.get("/api/probe/raise/throttled/")

    error = assert_envelope(response, 429, "throttled")
    assert response.headers["Retry-After"] == "60"
    assert error["message"] == "Demasiados intentos. Vuelve a intentarlo en 60 segundos."


def test_unhandled_exception_is_a_generic_500_without_personal_data(client, caplog):
    with caplog.at_level(logging.DEBUG):
        response = client.get("/api/probe/raise/unhandled/")

    error = assert_envelope(response, 500, "server_error")
    assert PERSONAL_DATA not in response.content.decode()
    assert PERSONAL_DATA not in error["message"]
    assert "RuntimeError" in caplog.text
    assert PERSONAL_DATA not in caplog.text


def test_method_not_allowed_keeps_its_status(client):
    response = client.delete("/api/probe/echo/")

    assert_envelope(response, 405, "validation_error")


def test_malformed_json_is_a_validation_error(client):
    response = client.post("/api/probe/echo/", data="{", content_type="application/json")

    assert_envelope(response, 400, "validation_error")


def test_unknown_api_path_returns_the_envelope(client):
    response = client.get("/api/probe/missing/")

    assert_envelope(response, 404, "not_found")


def test_non_drf_server_error_under_api_returns_the_envelope(client):
    client.raise_request_exception = False

    response = client.get("/api/probe/plain-error/")

    error = assert_envelope(response, 500, "server_error")
    assert PERSONAL_DATA not in error["message"]


def test_unknown_path_outside_api_is_not_json(client):
    response = client.get("/missing/")

    assert response.status_code == 404
    assert response.headers["Content-Type"].startswith("text/html")
