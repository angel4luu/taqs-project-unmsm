"""Routes under `/api/v1/`."""

from django.urls import path

from apps.reporting.api.views import OverviewView

urlpatterns = [
    path("reports/overview/", OverviewView.as_view(), name="reports-overview"),
]
