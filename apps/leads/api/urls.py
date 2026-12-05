"""Routes under `/api/v1/`."""

from django.urls import path, register_converter

from apps.leads.api.views import LeadDetailView, LeadListView, LeadNotesView, LeadStageView
from apps.leads.domain import PUBLIC_ID_PATTERN


class LeadCodeConverter:
    regex = PUBLIC_ID_PATTERN.removeprefix("^").removesuffix("$")

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


register_converter(LeadCodeConverter, "lead_code")

urlpatterns = [
    path("leads/", LeadListView.as_view(), name="leads"),
    path("leads/<lead_code:id>/", LeadDetailView.as_view(), name="lead"),
    path("leads/<lead_code:id>/stage/", LeadStageView.as_view(), name="lead-stage"),
    path("leads/<lead_code:id>/notes/", LeadNotesView.as_view(), name="lead-notes"),
]
