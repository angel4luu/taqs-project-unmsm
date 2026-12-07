"""The widget's chat contract: `{messages}` in, `{respuesta, fuente}` out (FR-001, FR-012)."""

from rest_framework import serializers

USER = "user"
ASSISTANT = "assistant"
MAX_MESSAGES = 20
MAX_USER_CONTENT = 500
# The assistant's own answers (~120 words) come back as history, so they may be longer.
MAX_ASSISTANT_CONTENT = 1500

ASK = "Escribe una pregunta."
TOO_LONG_USER = "Envía una pregunta de hasta 500 caracteres."
TOO_LONG_ASSISTANT = "Las respuestas anteriores no pueden superar 1500 caracteres."
BAD_ROLE = "El rol del mensaje no es válido."
EMPTY = "Envía al menos una pregunta."
TOO_MANY = "La conversación es muy larga. Inicia una nueva conversación."
LAST_NOT_USER = "El último mensaje debe ser una pregunta del visitante."


class Source:
    LLM = "llm"
    FAQ = "faq"
    CHOICES = [LLM, FAQ]


class ChatMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(
        choices=[USER, ASSISTANT],
        error_messages={"invalid_choice": BAD_ROLE, "required": BAD_ROLE, "null": BAD_ROLE},
    )
    content = serializers.CharField(
        max_length=MAX_ASSISTANT_CONTENT,
        error_messages={
            "blank": ASK,
            "required": ASK,
            "null": ASK,
            "invalid": ASK,
            "max_length": TOO_LONG_ASSISTANT,
        },
        help_text=(
            "At most 500 characters when role is user; earlier assistant answers up to 1,500."
        ),
    )

    def validate(self, attrs):
        if attrs["role"] == USER and len(attrs["content"]) > MAX_USER_CONTENT:
            raise serializers.ValidationError(TOO_LONG_USER)
        return attrs


class ChatSerializer(serializers.Serializer):
    messages = ChatMessageSerializer(
        many=True,
        min_length=1,
        max_length=MAX_MESSAGES,
        allow_empty=False,
        error_messages={
            "required": EMPTY,
            "null": EMPTY,
            "empty": EMPTY,
            "min_length": EMPTY,
            "max_length": TOO_MANY,
            "not_a_list": EMPTY,
        },
        help_text="Oldest first; final item must have role user.",
    )

    def validate_messages(self, messages):
        if messages[-1]["role"] != USER:
            raise serializers.ValidationError(LAST_NOT_USER)
        return messages


class ChatResponseSerializer(serializers.Serializer):
    respuesta = serializers.CharField(
        help_text="Short Spanish answer ending with an invitation to the registration form."
    )
    fuente = serializers.ChoiceField(choices=Source.CHOICES)


def first_message(errors) -> str:
    """The first Spanish message in nested DRF errors."""
    if isinstance(errors, dict):
        for value in errors.values():
            if found := first_message(value):
                return found
    elif isinstance(errors, list):
        for value in errors:
            if found := first_message(value):
                return found
    elif errors:
        return str(errors)
    return ""


# --- Feature 002: predictions and model card (Spanish field names, ADR-0013) ---
# Schema-only: the views return the dictionaries built by `apps.ia.predictions` and the stored
# model card unchanged; these serializers document their shape for the OpenAPI contract.

LEVELS = ["alta", "media", "baja", "postuló", "cerrado"]


class FactorSerializer(serializers.Serializer):
    factor = serializers.CharField()
    efecto = serializers.ChoiceField(choices=["sube", "baja"])
    peso = serializers.FloatField(help_text="Contribución, 2 decimales")


class PredictionSerializer(serializers.Serializer):
    probabilidad = serializers.FloatField(min_value=0, max_value=1, help_text="3 decimales")
    nivel = serializers.ChoiceField(choices=LEVELS)
    provisional = serializers.BooleanField(
        required=False, help_text="Solo interesados abiertos: true si tiene menos de 14 días."
    )
    factores = FactorSerializer(many=True, max_length=4)


class LevelCountsSerializer(serializers.Serializer):
    alta = serializers.IntegerField(min_value=0)
    media = serializers.IntegerField(min_value=0)
    baja = serializers.IntegerField(min_value=0)


class ForecastSerializer(serializers.Serializer):
    interesados = serializers.IntegerField(min_value=0)
    postulantes_actuales = serializers.IntegerField(min_value=0)
    abiertos = serializers.IntegerField(min_value=0)
    postulantes_esperados_de_abiertos = serializers.FloatField(help_text="1 decimal")
    postulantes_proyectados = serializers.IntegerField(min_value=0)
    conversion_proyectada = serializers.FloatField(help_text="Porcentaje, 1 decimal")
    abiertos_por_nivel = LevelCountsSerializer()


class PredictionsSerializer(serializers.Serializer):
    pronostico = ForecastSerializer()
    leads = serializers.DictField(
        child=PredictionSerializer(), help_text="Por identificador del interesado (PG-XXXXXX)."
    )


class DataSetSerializer(serializers.Serializer):
    procesos = serializers.ListField(child=serializers.CharField())
    n = serializers.IntegerField()
    tasa_postulacion = serializers.FloatField()


class DataSerializer(serializers.Serializer):
    entrenamiento = DataSetSerializer()
    prueba = DataSetSerializer()
    origen = serializers.CharField(help_text="Datos reales de la UPG o sintéticos calibrados")


class ConfusionMatrixSerializer(serializers.Serializer):
    vn = serializers.IntegerField()
    fp = serializers.IntegerField()
    fn = serializers.IntegerField()
    vp = serializers.IntegerField()


class MetricsSerializer(serializers.Serializer):
    accuracy = serializers.FloatField()
    precision = serializers.FloatField()
    recall = serializers.FloatField()
    f1 = serializers.FloatField()
    roc_auc = serializers.FloatField()
    matriz_confusion = ConfusionMatrixSerializer()


class ComparisonSerializer(serializers.Serializer):
    modelo = serializers.CharField()
    elegido = serializers.BooleanField()
    accuracy = serializers.FloatField()
    precision = serializers.FloatField()
    recall = serializers.FloatField()
    f1 = serializers.FloatField()
    roc_auc = serializers.FloatField()


class RocPointSerializer(serializers.Serializer):
    fpr = serializers.FloatField()
    tpr = serializers.FloatField()


class ImportanceSerializer(serializers.Serializer):
    variable = serializers.CharField()
    etiqueta = serializers.CharField()
    peso = serializers.FloatField()


class ParametersSerializer(serializers.Serializer):
    variables = serializers.ListField(child=serializers.CharField(), min_length=22, max_length=22)
    media = serializers.ListField(child=serializers.FloatField())
    desviacion = serializers.ListField(child=serializers.FloatField())
    coeficientes = serializers.ListField(child=serializers.FloatField())
    intercepto = serializers.FloatField()


class ModelCardSerializer(serializers.Serializer):
    version = serializers.CharField()
    entrenado = serializers.DateTimeField()
    algoritmo = serializers.CharField()
    objetivo = serializers.CharField()
    ventana_dias = serializers.IntegerField()
    datos = DataSerializer()
    umbral = serializers.FloatField(min_value=0, max_value=1)
    metricas = MetricsSerializer()
    comparacion = ComparisonSerializer(many=True)
    curva_roc = RocPointSerializer(many=True, max_length=25)
    importancia = ImportanceSerializer(many=True)
    parametros = ParametersSerializer()
