"""The widget's chat contract: `{messages}` in, `{respuesta, fuente}` out.

Phase 2 declares only the documented shape. The validation rules (user ≤500 / assistant ≤1,500
characters, final message from the visitor) arrive with T026.
"""

from rest_framework import serializers

USER = "user"
ASSISTANT = "assistant"
MAX_MESSAGES = 20
MAX_CONTENT = 1500


class Source:
    LLM = "llm"
    FAQ = "faq"
    CHOICES = [LLM, FAQ]


class ChatMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[USER, ASSISTANT])
    content = serializers.CharField(
        max_length=MAX_CONTENT,
        help_text=(
            "At most 500 characters when role is user; earlier assistant answers up to 1,500."
        ),
    )


class ChatSerializer(serializers.Serializer):
    messages = ChatMessageSerializer(
        many=True,
        min_length=1,
        max_length=MAX_MESSAGES,
        help_text="Oldest first; final item must have role user.",
    )


class ChatResponseSerializer(serializers.Serializer):
    respuesta = serializers.CharField(
        help_text="Short Spanish answer ending with an invitation to the registration form."
    )
    fuente = serializers.ChoiceField(choices=Source.CHOICES)
