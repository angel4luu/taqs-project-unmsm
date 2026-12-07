"""Registration limits (FR-004). Rates are in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`."""

from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class _RegistrationThrottle(SimpleRateThrottle):
    def get_rate(self):
        # Read on every request, so that settings overrides apply.
        return api_settings.DEFAULT_THROTTLE_RATES[self.scope]


class _AnonymousThrottle(_RegistrationThrottle):
    """Limits the public form per client IP."""

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class RegistrationBurstThrottle(_AnonymousThrottle):
    scope = "registration_burst"


class RegistrationSustainedThrottle(_AnonymousThrottle):
    scope = "registration_sustained"


class StaffRegistrationThrottle(_RegistrationThrottle):
    """Limits signed-in users per account."""

    scope = "registration_staff"

    def get_cache_key(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}
