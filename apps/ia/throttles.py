"""Visitor limits for the public assistant (FR-012, T044).

The trusted client IP is used only to derive an HMAC key that rotates every UTC day; the cache
holds that key and a count, never the IP. Counters live in the shared database cache and expire
with their window. If the cache is unavailable the request is refused with 503 (fail closed), so
no provider call can happen without abuse control.
"""

import datetime
import hashlib
import hmac
import math
import time

from django.conf import settings
from django.core.cache import cache
from rest_framework.settings import api_settings
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

from apps.core.exceptions import ServiceUnavailable

SCOPES = ("assistant_minute", "assistant_hour")
UNAVAILABLE = "El asistente no está disponible por ahora. Intenta de nuevo más tarde."


def clock() -> float:
    """Seconds since the epoch; patched in tests without touching the cache's own clock."""
    return time.time()


def visitor_key(ip: str, day: datetime.date | None = None) -> str:
    day = day or datetime.datetime.now(datetime.UTC).date()
    secret = hashlib.sha256(f"ia-throttle:{settings.SECRET_KEY}:{day.isoformat()}".encode())
    return hmac.new(secret.digest(), ip.encode(), hashlib.sha256).hexdigest()[:32]


class AssistantThrottle(BaseThrottle):
    def __init__(self):
        self._wait = None

    def allow_request(self, request, view):
        key = visitor_key(self.get_ident(request))
        now = clock()
        try:
            for scope in SCOPES:
                limit, duration = SimpleRateThrottle.parse_rate(
                    None, api_settings.DEFAULT_THROTTLE_RATES[scope]
                )
                window = int(now // duration)
                if self._count(f"ia:{scope}:{key}:{window}", duration) > limit:
                    self._wait = duration - (now % duration)
                    return False
        except ServiceUnavailable:
            raise
        except Exception as exc:  # the cache backend's own error types vary
            raise ServiceUnavailable(UNAVAILABLE) from exc
        return True

    @staticmethod
    def _count(cache_key: str, duration: int) -> int:
        cache.add(cache_key, 0, timeout=duration + 1)
        try:
            return cache.incr(cache_key)
        except ValueError:  # expired between add and incr
            cache.set(cache_key, 1, timeout=duration + 1)
            return 1

    def wait(self):
        return max(1, math.ceil(self._wait)) if self._wait is not None else None
