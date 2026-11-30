"""Staff sign-in."""

from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.api.serializers import StaffTokenSerializer, TokenResponseSerializer
from apps.accounts.throttles import LoginAccountThrottle
from apps.core.api.serializers import error_responses
from apps.core.exceptions import InvalidCredentials

EXAMPLES = [
    OpenApiExample(
        "signIn",
        request_only=True,
        value={"username": "personal@posgrado.demo", "password": "********"},
    ),
    OpenApiExample(
        "signedIn",
        response_only=True,
        status_codes=["200"],
        value={"access": "eyJhbGciOi...", "name": "Mesa de admisión", "role": "personal"},
    ),
    OpenApiExample(
        "invalidCredentials",
        response_only=True,
        status_codes=["401"],
        value={
            "error": {
                "code": InvalidCredentials.default_code,
                "message": InvalidCredentials.default_detail,
                "request_id": "a1b2c3d4",
            }
        },
    ),
]


class StaffTokenView(APIView):
    # No authentication, so a stale token in the portal never blocks a new sign-in.
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle, LoginAccountThrottle]
    throttle_scope = "login"

    @extend_schema(
        operation_id="obtainToken",
        tags=["auth"],
        summary="Staff sign-in",
        description="Returns one access token valid for 8 hours. There is no refresh endpoint.",
        auth=[],
        request=StaffTokenSerializer,
        responses={200: TokenResponseSerializer, **error_responses(400, 401, 429)},
        examples=EXAMPLES,
    )
    def post(self, request):
        serializer = StaffTokenSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return Response(TokenResponseSerializer(serializer.validated_data).data)
