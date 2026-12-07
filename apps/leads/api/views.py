"""Staff endpoints for working the funnel."""

from drf_spectacular.openapi import AutoSchema
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.selectors import get_cycle
from apps.core.api.serializers import error_responses
from apps.core.permissions import IsStaffRole, StaffAPIView
from apps.leads.api.serializers import (
    FollowUpRequestSerializer,
    LeadSerializer,
    NoteRequestSerializer,
    StageChangeSerializer,
)
from apps.leads.domain import PUBLIC_ID_PATTERN
from apps.leads.selectors import get_lead, leads_for_cycle
from apps.leads.services import add_note, change_stage, set_follow_up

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


class CompletePatchSchema(AutoSchema):
    """Documents a PATCH body as complete: the view validates it whole, never as partial."""

    def _get_request_body(self, direction="request"):
        # drf-spectacular marks every PATCH body partial, dropping `required` (contract: required).
        method, self.method = self.method, "PUT"
        try:
            return super()._get_request_body(direction)
        finally:
            self.method = method


class LeadDetailView(StaffAPIView, APIView):
    """The lead itself. Only the follow-up date can be changed here (FR-022)."""

    permission_classes = [IsStaffRole]
    schema = CompletePatchSchema()
    parser_classes = [JSONParser]

    @extend_schema(
        operation_id="updateLeadFollowUp",
        tags=["leads"],
        summary="Set, change or clear the next follow-up date",
        description="Only `follow_up_at` is read; any other field is ignored.",
        parameters=[LEAD_ID],
        request=FollowUpRequestSerializer,
        responses={200: LeadSerializer, **error_responses(400, 401, 404)},
    )
    def patch(self, request, id):  # noqa: A002 - the path parameter is called `id` in the contract
        serializer = FollowUpRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        set_follow_up(id, serializer.validated_data["follow_up_at"], actor=request.user)
        return Response(LeadSerializer(get_lead(id)).data)


class LeadNotesView(StaffAPIView, APIView):
    """The follow-up log. Notes are appended, never edited or deleted (FR-028)."""

    permission_classes = [IsStaffRole]
    parser_classes = [JSONParser]

    @extend_schema(
        operation_id="addLeadNote",
        tags=["leads"],
        summary="Append an interaction or internal note",
        description=(
            "The first `whatsapp`, `call` or `email` note on a lead never contacted sets "
            "`first_contacted_at`. A `note` (internal) does not."
        ),
        parameters=[LEAD_ID],
        request=NoteRequestSerializer,
        responses={201: LeadSerializer, **error_responses(400, 401, 404)},
    )
    def post(self, request, id):  # noqa: A002 - the path parameter is called `id` in the contract
        serializer = NoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        add_note(id, data["kind"], data["body"], actor=request.user)
        return Response(LeadSerializer(get_lead(id)).data, status=status.HTTP_201_CREATED)
