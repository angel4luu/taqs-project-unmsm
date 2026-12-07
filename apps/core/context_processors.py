"""Template context shared by the admin pages."""

from django.conf import settings


def environment(request):
    return {"demo_environment": settings.DEMO_ENVIRONMENT}
