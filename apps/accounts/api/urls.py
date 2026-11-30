"""Routes under `/api/v1/`."""

from django.urls import path

from apps.accounts.api.views import StaffTokenView

urlpatterns = [
    path("auth/token/", StaffTokenView.as_view(), name="token"),
]
