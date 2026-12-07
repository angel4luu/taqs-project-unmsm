"""Test-only URLconf: views that raise each error handled by `core.exceptions`."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404, JsonResponse
from django.urls import path
from django.views.decorators.csrf import csrf_exempt
from rest_framework import exceptions as drf
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken

from apps.core.exceptions import (
    CaptchaFailed,
    InvalidTransition,
    ModelUnavailable,
    ServiceUnavailable,
)
from config.urls import handler404, handler500  # noqa: F401

PERSONAL_DATA = "ana.perez@example.test"

ERRORS = {
    "validation": lambda: drf.ValidationError({"email": ["Revisa tu correo"]}),
    "validation-message": lambda: drf.ValidationError("Indica el motivo de no conversión"),
    "django-validation": lambda: DjangoValidationError({"body": ["Escribe una nota."]}),
    "not-authenticated": drf.NotAuthenticated,
    "authentication-failed": drf.AuthenticationFailed,
    "invalid-token": InvalidToken,
    "permission-denied": drf.PermissionDenied,
    "not-found": drf.NotFound,
    "http404": Http404,
    "throttled": lambda: drf.Throttled(wait=59.2),
    "invalid-transition": lambda: InvalidTransition("No se puede mover de «Nuevo» a «Inscrito»."),
    "captcha": CaptchaFailed,
    "unavailable": lambda: ServiceUnavailable("El asistente no está disponible por ahora."),
    "model-unavailable": lambda: ModelUnavailable(),
    "unhandled": lambda: RuntimeError(f"duplicate key: {PERSONAL_DATA}"),
}


class RaiseView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, kind):
        raise ERRORS[kind]()


class EchoView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    calls = []

    def post(self, request):
        self.calls.append(True)
        return Response({"length": len(request.data.get("text", ""))})


@csrf_exempt
def plain_error(request):
    raise RuntimeError(f"boom {PERSONAL_DATA}")


urlpatterns = [
    path("api/probe/raise/<str:kind>/", RaiseView.as_view()),
    path("api/probe/echo/", EchoView.as_view()),
    path("api/probe/plain-error/", plain_error),
    path("api/probe/ok/", lambda request: JsonResponse({"ok": True})),
]
