"""Staff endpoints for working the funnel."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.selectors import get_cycle
from apps.core.api.serializers import error_responses
from apps.core.permissions import IsStaffRole, StaffAPIView
from apps.leads.api.serializers import LeadSerializer, StageChangeSerializer
from apps.leads.domain import PUBLIC_ID_PATTERN
from apps.leads.selectors import get_lead, leads_for_cycle
from apps.leads.services import change_stage

LEAD_ID = OpenApiParameter(
    "id",
    {"type": "string", "pattern": PUBLIC_ID_PATTERN, "example": "PG-7K3M9Q"},
    OpenApiParameter.PATH,
    description="Lead public code",
    examples=[],
)


class LeadListView(StaffAPIView, ListAPIView):
    permission_classes = [IsStaffRole]
    serializer_class = LeadSerializer
    # About 1,000 leads per cycle: the portal derives all its views from one response (R8).
    pagination_class = None

    def get_queryset(self):
        cycle = self.request.query_params.get("cycle") or None
        if cycle:
            get_cycle(cycle)
        return leads_for_cycle(cycle)

    @extend_schema(
        operation_id="listLeads",
        tags=["leads"],
        summary="All leads of a cycle, with notes and stage history",
        description="Not paginated. Ordered by `created_at` descending.",
        parameters=[
            OpenApiParameter(
                "cycle",
                OpenApiTypes.STR,
                description="Admission cycle code (default the current cycle)",
                examples=[],
            )
        ],
        responses={200: LeadSerializer(many=True), **error_responses(401, 404)},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class LeadStageView(StaffAPIView, APIView):
    permission_classes = [IsStaffRole]
    parser_classes = [JSONParser]

    @extend_schema(
        operation_id="changeLeadStage",
        tags=["leads"],
        summary="Move a lead in the funnel",
        description=(
            "Allowed moves: new→contacted|lost, contacted→follow_up|enrolled|lost, "
            "follow_up→enrolled|lost, enrolled→exam|lost, exam→interview|lost, "
            "interview→admitted|lost, lost→follow_up (reopen). `loss_reason` is required for "
            "`lost`. An empty string means none."
        ),
        parameters=[LEAD_ID],
        request=StageChangeSerializer,
        responses={200: LeadSerializer, **error_responses(400, 401, 404, 409)},
    )
    def post(self, request, id):  # noqa: A002 - the path parameter is called `id` in the contract
        serializer = StageChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        change_stage(id, data["stage"], actor=request.user, loss_reason=data.get("loss_reason"))
        return Response(LeadSerializer(get_lead(id)).data)
