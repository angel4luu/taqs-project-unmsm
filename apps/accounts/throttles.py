"""Sign-in limits (FR-012). Rates are in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`.

The per-IP limit is DRF's `ScopedRateThrottle` with the `login` scope, set on the view.
"""

import hashlib
from collections.abc import Mapping

from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import UserManager


class LoginAccountThrottle(SimpleRateThrottle):
    """Limits the attempts on one account, whichever clients they come from."""

    scope = "login_account"

    def get_rate(self):
        # Read on every request, so that settings overrides apply.
        return api_settings.DEFAULT_THROTTLE_RATES[self.scope]

    def get_cache_key(self, request, view):
        username = request.data.get("username") if isinstance(request.data, Mapping) else None
        if not isinstance(username, str) or not username.strip():
            return None
        # Hashed, so the cache table holds no email and the key has a fixed length.
        ident = hashlib.sha256(UserManager.normalize_email(username).encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}
