"""Local development with Docker Compose."""

from .base import *  # noqa: F403
from .base import env

DEBUG = True
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Outgoing mail goes to the mailpit container (http://localhost:8025).
vars().update(env.email_url("EMAIL_URL", default="smtp://mailpit:1025"))
EMAIL_BACKEND = env("EMAIL_BACKEND", default=EMAIL_BACKEND)  # noqa: F405
