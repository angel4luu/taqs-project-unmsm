"""The only public write endpoint."""

from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.core.api.serializers import error_responses
from apps.core.exceptions import CaptchaFailed
from apps.core.permissions import IsStaffRole
from apps.intake.api.serializers import RegistrationResponseSerializer, RegistrationSerializer
from apps.intake.throttles import (
    RegistrationBurstThrottle,
    RegistrationSustainedThrottle,
    StaffRegistrationThrottle,
)
from apps.intake.turnstile import get_verifier
from apps.leads.domain import ConsentSource
from apps.leads.services import register_lead

# The same for new and duplicate registrations, so nothing is revealed about earlier ones.
THANKS = "¡Gracias! Te contactaremos pronto."

EXAMPLES = [
    OpenApiExample(
        "publicForm",
        request_only=True,
        value={
            "first_name": "María",
            "last_name": "Quispe Rojas",
            "email": "maria@example.com",
            "phone": "987654321",
            "program": "mia",
            "channel": "instagram",
            "preferred_contact": "whatsapp",
            "message": "¿Tienen horarios de fin de semana?",
            "consent": True,
            "promo_opt_in": False,
            "turnstile_token": "XXXX.DUMMY.TOKEN.XXXX",
        },
    ),
    OpenApiExample(
        "registered",
        response_only=True,
        status_codes=["201"],
        value={"id": "PG-7K3M9Q", "message": THANKS},
    ),
    OpenApiExample(
        "captchaFailed",
        response_only=True,
        status_codes=["400"],
        value={
            "error": {
                "code": CaptchaFailed.default_code,
                "message": CaptchaFailed.default_detail,
                "request_id": "a1b2c3d4",
            }
        },
    ),
]


class RegistrationView(APIView):
    # A request without a token is anonymous. An invalid or expired token is refused (R4).
    authentication_classes = [JWTAuthentication]
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_classes = [
        RegistrationBurstThrottle,
        RegistrationSustainedThrottle,
        StaffRegistrationThrottle,
    ]

    @extend_schema(
        operation_id="createRegistration",
        tags=["registration"],
        summary="Register interest in a program",
        request=RegistrationSerializer,
        responses={201: RegistrationResponseSerializer, **error_responses(400, 401, 403, 429)},
        examples=EXAMPLES,
    )
    def post(self, request):
        staff = request.user.is_authenticated
        if staff and not IsStaffRole().has_permission(request, self):
            raise PermissionDenied(IsStaffRole.message)
        serializer = RegistrationSerializer(data=request.data, context={"staff": staff})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if staff:
            # Manual entry by the Unidad de Posgrado: no bot check, and the staff member is the
            # actor (R4).
            result = register_lead(data, source=ConsentSource.STAFF, actor=request.user)
        else:
            # Before anything is stored.
            if not get_verifier()(data["turnstile_token"], BaseThrottle().get_ident(request)):
                raise CaptchaFailed()
            result = register_lead(data, source=ConsentSource.WEB_FORM)
        body = {"id": result.lead.public_id, "message": THANKS}
        return Response(RegistrationResponseSerializer(body).data, status=201)
