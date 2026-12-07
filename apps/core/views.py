"""Health checks used by the hosting platform."""

from django.db import Error, connection
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

HealthSerializer = inline_serializer("Health", {"status": serializers.CharField()})


class PublicHealthView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []


class LiveView(PublicHealthView):
    @extend_schema(
        operation_id="healthLive",
        summary="Process is up (no database access)",
        tags=["health"],
        auth=[],
        responses={200: HealthSerializer},
    )
    def get(self, request):
        return Response({"status": "ok"})


class ReadyView(PublicHealthView):
    @extend_schema(
        operation_id="healthReady",
        summary="Database reachable",
        tags=["health"],
        auth=[],
        responses={
            200: HealthSerializer,
            503: OpenApiResponse(HealthSerializer, description="Database unavailable"),
        },
    )
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Error:
            return Response({"status": "unavailable"}, status=503)
        return Response({"status": "ok"})


live = LiveView.as_view()
ready = ReadyView.as_view()
