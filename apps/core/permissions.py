"""Deny by default: staff operations need a staff role (FR-013).

DRF imports this module while it is still loading `rest_framework.views` (this is the default
permission class), so nothing here may import that module.
"""

from django.conf import settings
from django.utils.module_loading import import_string
from rest_framework.permissions import BasePermission


class IsStaffRole(BasePermission):
    """An authenticated user whose role is `personal` or `director`."""

    message = "No tienes permiso para realizar esta acción."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return import_string(settings.STAFF_ROLE_RESOLVER)(user) is not None


class StaffAPIView:
    """Mixin for staff views: their responses are never cached (R14).

    List it before the DRF view class: `class LeadStageView(StaffAPIView, APIView)`.
    """

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response
