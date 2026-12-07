"""Test-only URLconf: a staff view with the default authentication and permissions."""

from django.urls import path
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import StaffAPIView
from config.urls import handler404, handler500  # noqa: F401


class StaffProbeView(StaffAPIView, APIView):
    def get(self, request):
        return Response({"ok": True})


urlpatterns = [path("api/probe/staff/", StaffProbeView.as_view())]
