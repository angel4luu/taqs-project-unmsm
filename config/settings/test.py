"""Test run (pytest). Tests always use PostgreSQL, from DATABASE_URL."""

from .base import *  # noqa: F403

DEBUG = False

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Tests run without `collectstatic`, so there is no static directory to scan.
WHITENOISE_AUTOREFRESH = True

# Never call Cloudflare from tests.
TURNSTILE_VERIFIER = "apps.intake.turnstile.FakeVerifier"

# Throttle rates live in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] (base settings), so a test
# can override them with the pytest-django `settings` fixture.
