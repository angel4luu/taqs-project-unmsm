"""The public admission assistant endpoint (feature 006)."""

from drf_spectacular.utils import extend_schema
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.core.api.serializers import error_responses
from apps.core.exceptions import ServiceUnavailable
from apps.ia.api.serializers import ChatResponseSerializer, ChatSerializer

UNAVAILABLE = "El asistente no está disponible por ahora. Intenta de nuevo más tarde."


class ChatView(APIView):
    # Anonymous, and no authentication at all: a stale staff token left in the browser must
    # never turn a visitor's question into a 401.
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    @extend_schema(
        operation_id="answerAdmissionQuestion",
        tags=["admission-assistant"],
        summary="Answer a public admission question",
        auth=[],
        request=ChatSerializer,
        responses={200: ChatResponseSerializer, **error_responses(400, 429, 503)},
    )
    def post(self, request):
        # Temporary stub until US1 (T025–T027) wires the answer service.
        raise ServiceUnavailable(UNAVAILABLE)
