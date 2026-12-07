"""Staff IA endpoints (feature 002): predictions and the model card.

Kept apart from `views.py` so the public chat view never loads the lead-reading modules
(research R10). Default permission: `IsStaffRole` (both staff roles, G13).
"""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.serializers import error_responses
from apps.core.exceptions import ModelUnavailable
from apps.ia.api.serializers import ModelCardSerializer, PredictionsSerializer
from apps.ia.predictions import current_predictions
from apps.ia.selectors import active_model


class PredictionsView(APIView):
    @extend_schema(
        operation_id="getPredictions",
        tags=["ia"],
        summary="Application probability for every lead of the current cycle, plus the forecast",
        description=(
            "Computed on request with the active model. Leads are keyed by public_id. Applied "
            "leads get `postuló`, lost leads `cerrado`; neither has factors or `provisional`. "
            "503 `model_unavailable` until a model is published."
        ),
        responses={200: PredictionsSerializer, **error_responses(401, 403, 503)},
    )
    def get(self, request):
        return Response(current_predictions())


class ModelCardView(APIView):
    @extend_schema(
        operation_id="getModelCard",
        tags=["ia"],
        summary="The active model version's card",
        description=(
            "Exactly as stored by the training run. 503 `model_unavailable` until a model is "
            "published."
        ),
        responses={200: ModelCardSerializer, **error_responses(401, 403, 503)},
    )
    def get(self, request):
        model = active_model()
        if model is None:
            raise ModelUnavailable()
        return Response(model.card)
