"""Routes under `/api/v1/`."""

from django.urls import path

from apps.ia.api.analytics_views import ModelCardView, PredictionsView
from apps.ia.api.views import ChatView

urlpatterns = [
    path("ia/chat/", ChatView.as_view(), name="ia-chat"),
    path("ia/predictions/", PredictionsView.as_view(), name="ia-predictions"),
    path("ia/model/", ModelCardView.as_view(), name="ia-model"),
]
