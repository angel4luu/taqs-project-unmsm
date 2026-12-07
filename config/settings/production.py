"""Deployed environments: DEBUG off and HTTPS only (R14). TLS is terminated by the proxy."""

from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, STORAGES, env

DEBUG = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# Render's health check calls the service over plain HTTP; a 301 would count as healthy even
# with the database down, so the health endpoints answer directly (feature 005).
SECURE_REDIRECT_EXEMPT = [r"^health/"]

# Render sets the service's own hostname (feature 005, R4).
if render_hostname := env("RENDER_EXTERNAL_HOSTNAME", default=""):
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, render_hostname]

STORAGES = {
    **STORAGES,
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
