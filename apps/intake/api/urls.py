"""Routes under `/api/v1/`."""

from django.urls import path

from apps.intake.api.views import RegistrationView

urlpatterns = [
    path("registrations/", RegistrationView.as_view(), name="registrations"),
]
