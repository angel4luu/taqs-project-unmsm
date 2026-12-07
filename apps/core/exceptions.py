"""The single API error envelope (R13): `{"error": {code, message, details?, request_id}}`."""

import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import RequestDataTooBig
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404, JsonResponse
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error
from rest_framework.settings import api_settings
from rest_framework.views import set_rollback

from apps.core.logging import traceback_without_message

logger = logging.getLogger("apps.errors")

INVALID_DATA = "Algunos datos no son válidos."
MALFORMED_REQUEST = "La solicitud no tiene un formato válido."
REQUEST_TOO_LARGE = "La solicitud es demasiado grande."
SESSION_EXPIRED = "Tu sesión expiró. Vuelve a ingresar."
NOT_FOUND = "No encontramos el interesado."
SERVER_ERROR = "Ocurrió un error inesperado. Intenta de nuevo."


class InvalidTransition(exceptions.APIException):
    """A funnel move the state machine does not allow."""

    status_code = 409
    default_code = "invalid_transition"
    default_detail = "Ese cambio de etapa no está permitido."


class CaptchaFailed(exceptions.APIException):
    status_code = 400
    default_code = "captcha_failed"
    default_detail = "No pudimos verificar que no eres un robot. Intenta de nuevo."


class ServiceUnavailable(exceptions.APIException):
    """A dependency the endpoint needs (for example the shared cache) is down. Retry later."""

    status_code = 503
    default_code = "service_unavailable"
    default_detail = "El servicio no está disponible por ahora. Intenta de nuevo más tarde."


class ModelUnavailable(exceptions.APIException):
    """No prediction model has been published yet (feature 002, G15)."""

    status_code = 503
    default_code = "model_unavailable"
    default_detail = "El modelo de predicción aún no está disponible."


class InvalidCredentials(exceptions.AuthenticationFailed):
    """A failed sign-in. The message never says whether the account exists."""

    default_code = "invalid_credentials"
    default_detail = "Usuario o contraseña incorrectos"


def error_body(request, code, message, details=None) -> dict:
    error = {"code": code, "message": message}
    if details:
        error["details"] = details
    error["request_id"] = getattr(request, "request_id", "")
    return {"error": error}


def error_json(request, status, code, message) -> JsonResponse:
    """The envelope for responses produced outside DRF views."""
    return JsonResponse(error_body(request, code, message), status=status)


def api_exception_handler(exc, context):
    request = context.get("request")
    exc = _to_api_exception(exc)
    headers = {}
    details = None

    if isinstance(exc, exceptions.ValidationError):
        status, code = 400, "validation_error"
        details = _field_messages(exc.detail)
        # An error that belongs to no field carries its own message.
        only_general = set(details) == {api_settings.NON_FIELD_ERRORS_KEY}
        message = next(iter(details.values()))[0] if only_general else INVALID_DATA
    elif isinstance(exc, InvalidCredentials):
        status, code, message = 401, exc.default_code, str(exc.detail)
    elif isinstance(exc, exceptions.NotAuthenticated | exceptions.AuthenticationFailed):
        status, code, message = 401, "not_authenticated", SESSION_EXPIRED
    elif isinstance(exc, exceptions.PermissionDenied):
        status, code, message = 403, "permission_denied", str(exc.detail)
    elif isinstance(exc, exceptions.NotFound):
        status, code, message = 404, "not_found", NOT_FOUND
    elif isinstance(exc, exceptions.Throttled):
        status, code = 429, "throttled"
        if exc.wait is None:
            message = "Demasiados intentos. Vuelve a intentarlo en unos minutos."
        else:
            wait = int(exc.wait)
            headers["Retry-After"] = str(wait)
            message = f"Demasiados intentos. Vuelve a intentarlo en {wait} segundos."
    elif isinstance(exc, InvalidTransition | CaptchaFailed | ServiceUnavailable | ModelUnavailable):
        status, code, message = exc.status_code, exc.default_code, str(exc.detail)
    elif isinstance(exc, exceptions.APIException) and exc.status_code < 500:
        # Wrong method, media type or malformed body: keep the status.
        status, code = exc.status_code, "validation_error"
        malformed = isinstance(exc, exceptions.ParseError)
        message = MALFORMED_REQUEST if malformed else str(exc.detail)
    else:
        status, code, message = 500, "server_error", SERVER_ERROR
        logger.error("Unhandled error\n%s", traceback_without_message(type(exc), exc.__traceback__))

    if auth_header := getattr(exc, "auth_header", None):
        headers["WWW-Authenticate"] = auth_header
    set_rollback()
    return Response(error_body(request, code, message, details), status=status, headers=headers)


def _to_api_exception(exc):
    """Translate Django's exceptions into their DRF equivalents."""
    if isinstance(exc, Http404):
        return exceptions.NotFound()
    if isinstance(exc, DjangoPermissionDenied):
        return exceptions.PermissionDenied()
    if isinstance(exc, DjangoValidationError):
        return exceptions.ValidationError(as_serializer_error(exc))
    if isinstance(exc, RequestDataTooBig):
        return exceptions.ValidationError(REQUEST_TOO_LARGE)
    return exc


def _field_messages(detail, field="") -> dict[str, list[str]]:
    """Flatten DRF error details into `{field: [messages]}`. Nested fields are dotted."""
    key = field or api_settings.NON_FIELD_ERRORS_KEY
    if isinstance(detail, dict):
        items = detail.items()
    elif isinstance(detail, list) and any(isinstance(item, dict | list) for item in detail):
        items = enumerate(detail)
    elif isinstance(detail, list):
        return {key: [str(item) for item in detail]} if detail else {}
    else:
        return {key: [str(detail)]}
    messages = {}
    for name, value in items:
        messages.update(_field_messages(value, f"{field}.{name}" if field else str(name)))
    return messages
