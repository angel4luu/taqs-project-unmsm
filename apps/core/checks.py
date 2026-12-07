"""Deployment checks (feature 005). Run only by `manage.py check --deploy`.

All are warnings, so CI's `check --deploy` passes without staging secrets, while
`bin/start-web.sh` on Render runs `check --deploy --fail-level WARNING` and refuses to start.
Messages name settings, never their values.
"""

from django.conf import settings
from django.core.checks import Info, Tags, register
from django.core.checks import Warning as CheckWarning

REAL_VERIFIER = "apps.intake.turnstile.verify"
TEST_SECRET_PREFIXES = ("1x0000", "2x0000", "3x0000")
CONSOLE_BACKEND = "django.core.mail.backends.console.EmailBackend"
NON_DELIVERING_BACKENDS = {
    CONSOLE_BACKEND,
    "django.core.mail.backends.locmem.EmailBackend",
    "django.core.mail.backends.dummy.EmailBackend",
}
GMAIL_BACKEND = "apps.notifications.backends.GmailAPIBackend"
GMAIL_SETTINGS = ("GMAIL_API_CLIENT_ID", "GMAIL_API_CLIENT_SECRET", "GMAIL_API_REFRESH_TOKEN")


def _warn(condition, message, number):
    return [CheckWarning(message, id=f"core.W{number:03d}")] if condition else []


@register(Tags.security, deploy=True)
def check_turnstile(app_configs, **kwargs):
    secret = getattr(settings, "TURNSTILE_SECRET_KEY", "")
    if _demo_bypass_active():
        # Not fatal: start-up shows that public registration has no bot check (feature 005).
        return [
            Info(
                "TURNSTILE_DEMO_BYPASS is on: public registration skips the bot check "
                "(demo environment only).",
                id="core.I001",
            )
        ]
    return [
        *_warn(
            not secret,
            "TURNSTILE_SECRET_KEY is not set; public registration cannot verify the bot check.",
            1,
        ),
        *_warn(
            bool(secret) and secret.startswith(TEST_SECRET_PREFIXES),
            "TURNSTILE_SECRET_KEY is a Cloudflare test secret.",
            2,
        ),
        *_warn(
            getattr(settings, "TURNSTILE_VERIFIER", REAL_VERIFIER) != REAL_VERIFIER,
            "TURNSTILE_VERIFIER is not the real verifier.",
            3,
        ),
    ]


@register(Tags.security, deploy=True)
def check_cors(app_configs, **kwargs):
    origins = list(getattr(settings, "CORS_ALLOWED_ORIGINS", []))
    regexes = list(getattr(settings, "CORS_ALLOWED_ORIGIN_REGEXES", []))
    bad = (not origins and not regexes) or any(not o.startswith("https://") for o in origins)
    return _warn(bad, "CORS must list the frontend's HTTPS origins.", 4)


@register(Tags.security, deploy=True)
def check_hosts(app_configs, **kwargs):
    hosts = list(settings.ALLOWED_HOSTS)
    return _warn(not hosts or "*" in hosts, "ALLOWED_HOSTS must list the service's hostnames.", 5)


@register(Tags.security, deploy=True)
def check_portal_url(app_configs, **kwargs):
    url = getattr(settings, "PORTAL_BASE_URL", "")
    return _warn(
        not url.startswith("https://"),
        "PORTAL_BASE_URL must be the frontend's HTTPS address.",
        6,
    )


@register(Tags.security, deploy=True)
def check_assistant_provider(app_configs, **kwargs):
    enabled = getattr(settings, "ASSISTANT_GEMINI_ENABLED", False)
    approved = getattr(settings, "ASSISTANT_GEMINI_APPROVED", False)
    return _warn(
        enabled and not approved,
        "The assistant's external provider is enabled without approval.",
        7,
    )


@register(Tags.security, deploy=True)
def check_email(app_configs, **kwargs):
    backend = settings.EMAIL_BACKEND
    delivers = backend not in NON_DELIVERING_BACKENDS
    return [
        *_warn(
            getattr(settings, "DEMO_ENVIRONMENT", False)
            and delivers
            and not getattr(settings, "EMAIL_ALLOWED_RECIPIENTS", []),
            "A demo environment must not send real email without an allow-list.",
            8,
        ),
        *_warn(
            backend == CONSOLE_BACKEND,
            "The console email backend prints email content to the logs; "
            "configure a real or dummy backend.",
            9,
        ),
        *_warn(
            backend == GMAIL_BACKEND
            and not all(getattr(settings, name, "") for name in GMAIL_SETTINGS),
            "The Gmail API email backend needs its client ID, client secret and refresh token.",
            10,
        ),
    ]


def _demo_bypass_active():
    return getattr(settings, "TURNSTILE_DEMO_BYPASS", False) and getattr(
        settings, "DEMO_ENVIRONMENT", False
    )


@register(Tags.security, deploy=True)
def check_demo_bypass(app_configs, **kwargs):
    return _warn(
        getattr(settings, "TURNSTILE_DEMO_BYPASS", False)
        and not getattr(settings, "DEMO_ENVIRONMENT", False),
        "TURNSTILE_DEMO_BYPASS is only allowed in a demo environment.",
        11,
    )
