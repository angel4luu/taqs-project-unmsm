"""Staff IA endpoints (feature 002): predictions and the model card.

Kept apart from `views.py` so the public chat view never loads the lead-reading modules
(research R10). Default permission: `IsStaffRole` (both staff roles, G13).
"""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.serializers import error_responses
from apps.ia.api.serializers import PredictionsSerializer
from apps.ia.predictions import current_predictions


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
