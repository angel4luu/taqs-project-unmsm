"""Settings shared by every environment. Values come from environment variables (12-factor)."""

from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env()
# Convenience for runs outside Docker. Real environment variables take precedence.
if (BASE_DIR / ".env").is_file():
    env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "apps.core",
    "apps.accounts",
    "apps.catalog",
    "apps.leads",
    "apps.intake",
    "apps.ia",
    "apps.reporting",
    "apps.notifications",
]

MIDDLEWARE = [
    # First, so that every response and log line carries the request ID.
    "apps.core.middleware.RequestIDMiddleware",
    "apps.core.logging.AccessLogMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Before anything that can answer by itself, so those responses carry CORS headers too.
    "corsheaders.middleware.CorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.core.middleware.BodySizeLimitMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.environment",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# The throttles are backed by the database cache (`manage.py createcachetable`).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cache_table",
    }
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# Request body limit (R13).
DATA_UPLOAD_MAX_MEMORY_SIZE = 10240
# Larger limits for specific `/api/` paths. A full legal assistant conversation (20 messages,
# accented text) is about 42 KB, so the chat route alone allows 48 KiB (feature 006).
BODY_SIZE_LIMIT_OVERRIDES = {"/api/v1/ia/chat/": 49152}

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.IsStaffRole"],
    # The backend renders no HTML of its own, so there is no browsable API.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Trusted proxies in front of the app, used to find the client IP when throttling.
    "NUM_PROXIES": env.int("NUM_PROXIES", default=1),
    "DEFAULT_THROTTLE_RATES": {
        # Public registration, per client IP (FR-004).
        "registration_burst": env("THROTTLE_REGISTRATION_BURST", default="3/min"),
        "registration_sustained": env("THROTTLE_REGISTRATION_SUSTAINED", default="10/hour"),
        # Signed-in users, per account.
        "registration_staff": env("THROTTLE_REGISTRATION_STAFF", default="120/min"),
        # Staff sign-in: per client IP and per account (FR-012).
        "login": env("THROTTLE_LOGIN", default="5/min"),
        "login_account": env("THROTTLE_LOGIN_ACCOUNT", default="10/hour"),
        # Public admission assistant, per visitor (feature 006, FR-012).
        "assistant_minute": env("THROTTLE_ASSISTANT_MINUTE", default="10/min"),
        "assistant_hour": env("THROTTLE_ASSISTANT_HOUR", default="60/hour"),
    },
}

# One access token per shift, with no refresh, rotation or blacklist (ADR-0010).
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "USER_ID_FIELD": "id",
    "AUTH_HEADER_TYPES": ("Bearer",),
    "UPDATE_LAST_LOGIN": True,
}

# Only the API is called cross-origin, with bearer tokens and never cookies (R14).
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOWED_ORIGIN_REGEXES = env.list("CORS_ALLOWED_ORIGIN_REGEXES", default=[])
CORS_ALLOW_METHODS = ["GET", "POST", "PATCH", "OPTIONS"]
CORS_ALLOW_CREDENTIALS = False
CORS_URLS_REGEX = r"^/api/.*$"

SPECTACULAR_SETTINGS = {
    "TITLE": "Posgrado FISI Admissions CRM API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # The bearer security scheme is declared in apps/core/schema.py.
    "ENUM_NAME_OVERRIDES": {
        "Stage": "apps.leads.domain.Stage.choices",
        "Channel": "apps.leads.domain.Channel.choices",
        "ContactMethod": "apps.leads.domain.ContactMethod.choices",
        "NoteKind": "apps.leads.domain.NoteKind.choices",
        "LossReason": "apps.leads.domain.LossReason.choices",
    },
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "config.schema.add_shared_components",
    ],
}

# JSON logs on stdout. Request bodies and personal data are never logged (R15).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "apps.core.logging.RequestIDFilter"}},
    "formatters": {"json": {"()": "apps.core.logging.JsonFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "json",
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    # Replace Django's default handlers (including e-mails to admins).
    "loggers": {"django": {"handlers": [], "level": "INFO", "propagate": True}},
}

# Project settings
# `core` imports no other app, so its permission reaches the role rules through this path.
STAFF_ROLE_RESOLVER = "apps.accounts.services.role_for"
CONSENT_TEXT_VERSION = env("CONSENT_TEXT_VERSION", default="v1-2026-11")
PLACEHOLDER_EMAIL_DOMAIN = env("PLACEHOLDER_EMAIL_DOMAIN", default="sin-correo.local")
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="")
TURNSTILE_VERIFIER = env("TURNSTILE_VERIFIER", default="apps.intake.turnstile.verify")
# Demo staging only (feature 005): accept public registrations without a bot-check token while
# the frontend has no Turnstile widget. Ignored unless DEMO_ENVIRONMENT is true; core.W011.
TURNSTILE_DEMO_BYPASS = env.bool("TURNSTILE_DEMO_BYPASS", default=False)
DEMO_DATA_ALLOWED = env.bool("DEMO_DATA_ALLOWED", default=False)
# Shows the "Entorno de demostración" banner in the admin (feature 005).
DEMO_ENVIRONMENT = env.bool("DEMO_ENVIRONMENT", default=False)
DEMO_USER_PASSWORD = env("DEMO_USER_PASSWORD", default="")

# Outbound notifications (feature 003). The local and test settings override the backend.
vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
# An explicit backend wins over EMAIL_URL. Staging uses the Gmail API backend (ADR-0014).
EMAIL_BACKEND = env("EMAIL_BACKEND", default=EMAIL_BACKEND)  # noqa: F821
GMAIL_API_CLIENT_ID = env("GMAIL_API_CLIENT_ID", default="")
GMAIL_API_CLIENT_SECRET = env("GMAIL_API_CLIENT_SECRET", default="")
GMAIL_API_REFRESH_TOKEN = env("GMAIL_API_REFRESH_TOKEN", default="")
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=5)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Posgrado FISI <admision@posgrado.demo>")
NOTIFICATIONS_REPLY_TO = env("NOTIFICATIONS_REPLY_TO", default="admision@posgrado.demo")
EMAIL_ALLOWED_RECIPIENTS = env.list("EMAIL_ALLOWED_RECIPIENTS", default=[])
NOTIFICATIONS_UNDELIVERABLE_DOMAINS = env.list(
    "NOTIFICATIONS_UNDELIVERABLE_DOMAINS",
    default=[
        "example.com",
        "example.net",
        "example.org",
        ".invalid",
        ".test",
        ".example",
        ".localhost",
    ],
)
PORTAL_BASE_URL = env("PORTAL_BASE_URL", default="http://localhost:3000").rstrip("/")
UPG_CONTACT_EMAIL = env("UPG_CONTACT_EMAIL", default="admision@posgrado.demo")
UPG_CONTACT_WHATSAPP = env("UPG_CONTACT_WHATSAPP", default="+51 999 999 999")
UPG_CONTACT_HOURS = env("UPG_CONTACT_HOURS", default="lunes a viernes de 9:00 a 17:00")
DIGEST_UNATTENDED_HOURS = env.int("DIGEST_UNATTENDED_HOURS", default=48)
DIGEST_INACTIVE_DAYS = env.int("DIGEST_INACTIVE_DAYS", default=3)
DIGEST_SEND_AFTER = env("DIGEST_SEND_AFTER", default="08:00")
DIGEST_WEEKDAYS = env("DIGEST_WEEKDAYS", default="0-5")

# Admission assistant (feature 006, ADR-0012). Gemini stays off unless BOTH flags are true:
# ENABLED is the technical switch, APPROVED records the paid-project and privacy gate.
GEMINI_API_KEY = env("GEMINI_API_KEY", default="")
ASSISTANT_GEMINI_ENABLED = env.bool("ASSISTANT_GEMINI_ENABLED", default=False)
ASSISTANT_GEMINI_APPROVED = env.bool("ASSISTANT_GEMINI_APPROVED", default=False)
ASSISTANT_GEMINI_MODEL = env("ASSISTANT_GEMINI_MODEL", default="gemini-3.5-flash-lite")
ASSISTANT_GEMINI_TIMEOUT_SECONDS = env.float("ASSISTANT_GEMINI_TIMEOUT_SECONDS", default=8.0)
ASSISTANT_GEMINI_MAX_OUTPUT_TOKENS = env.int("ASSISTANT_GEMINI_MAX_OUTPUT_TOKENS", default=400)
# Shared by every Gemini model in a UTC month.
ASSISTANT_MONTHLY_CAP_USD = Decimal(env("ASSISTANT_MONTHLY_CAP_USD", default="5.00"))
# Conservative paid-tier prices per million tokens, used to reserve budget before a call.
ASSISTANT_INPUT_USD_PER_MTOK = Decimal(env("ASSISTANT_INPUT_USD_PER_MTOK", default="0.50"))
ASSISTANT_OUTPUT_USD_PER_MTOK = Decimal(env("ASSISTANT_OUTPUT_USD_PER_MTOK", default="2.00"))
# Cycle codes whose dates come from demo seed data and must be labelled as demo dates.
ASSISTANT_DEMO_CYCLE_CODES = env.list("ASSISTANT_DEMO_CYCLE_CODES", default=["2027-I"])
# Dotted path of the provider factory; tests swap in a fake.
ASSISTANT_PROVIDER = env("ASSISTANT_PROVIDER", default="apps.ia.providers.default_provider")
