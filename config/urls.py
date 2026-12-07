"""Root URL configuration."""

from django.contrib import admin
from django.urls import include, path
from django.views import defaults
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core import views as core_views
from apps.core.exceptions import NOT_FOUND, SERVER_ERROR, error_json

# Each app adds its routes here.
api_v1_patterns = [
    path("", include("apps.accounts.api.urls")),
    path("", include("apps.intake.api.urls")),
    path("", include("apps.leads.api.urls")),
    path("", include("apps.ia.api.urls")),
    path("", include("apps.reporting.api.urls")),
]

urlpatterns = [
    path("api/v1/", include(api_v1_patterns)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("gestion/", admin.site.urls),
    path("health/live", core_views.live),
    path("health/ready", core_views.ready),
]


def handler404(request, exception):
    if request.path_info.startswith("/api/"):
        return error_json(request, 404, "not_found", NOT_FOUND)
    return defaults.page_not_found(request, exception)


def handler500(request):
    if request.path_info.startswith("/api/"):
        return error_json(request, 500, "server_error", SERVER_ERROR)
    return defaults.server_error(request)
