"""The public admission assistant endpoint (feature 006)."""

from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.serializers import error_responses
from apps.ia.api.serializers import ChatResponseSerializer, ChatSerializer, first_message
from apps.ia.services import answer_chat
from apps.ia.throttles import AssistantThrottle

EXAMPLES = [
    OpenApiExample(
        "question",
        request_only=True,
        value={
            "messages": [
                {
                    "role": "user",
                    "content": "¿Cuáles son los requisitos para la maestría en "
                    "Inteligencia Artificial?",
                }
            ]
        },
    ),
    OpenApiExample(
        "faq",
        response_only=True,
        status_codes=["200"],
        value={
            "respuesta": "Puedo ayudarte con programas, requisitos, fechas, modalidad, costos "
            "y el proceso de admisión al posgrado de la FISI-UNMSM. Déjanos tus datos en el "
            "formulario Quiero información y te contactamos.",
            "fuente": "faq",
        },
    ),
]


class ChatView(APIView):
    # Anonymous, and no authentication at all: a stale staff token left in the browser must
    # never turn a visitor's question into a 401.
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [JSONParser]
    # Refuses with 429 over the visitor limits and 503 when the cache is down (fail closed).
    throttle_classes = [AssistantThrottle]

    @extend_schema(
        operation_id="answerAdmissionQuestion",
        tags=["admission-assistant"],
        summary="Answer a public admission question",
        description=(
            "Anonymous. At most 10 requests/minute and 60/hour per visitor. The final message "
            "must be from the visitor. Answers come from Gemini when it is enabled and approved, "
            "otherwise from the FAQ. No conversation is stored."
        ),
        auth=[],
        request=ChatSerializer,
        responses={200: ChatResponseSerializer, **error_responses(400, 429, 503)},
        examples=EXAMPLES,
    )
    def post(self, request):
        serializer = ChatSerializer(data=request.data)
        if not serializer.is_valid():
            raise ValidationError(first_message(serializer.errors))
        answer = answer_chat(serializer.validated_data["messages"])
        body = ChatResponseSerializer({"respuesta": answer.respuesta, "fuente": answer.fuente})
        # Answers depend on the conversation and on live facts: never cache them.
        return Response(body.data, headers={"Cache-Control": "no-store"})
