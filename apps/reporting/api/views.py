"""Report views (feature 002). Default permission: `IsStaffRole` (both staff roles, G13)."""

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.serializers import error_responses
from apps.reporting.api.serializers import OverviewSerializer
from apps.reporting.selectors import current_projection, cycle_history


class OverviewView(APIView):
    @extend_schema(
        operation_id="getReportsOverview",
        tags=["reports"],
        summary="Per-cycle history and the current cycle's projection",
        description="Works without a trained model.",
        responses={200: OverviewSerializer, **error_responses(401, 403)},
    )
    def get(self, request):
        today = timezone.localdate()  # America/Lima
        body = {"historico": cycle_history(), "proyeccion": current_projection(today)}
        return Response(OverviewSerializer(body).data)
