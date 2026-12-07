"""Deployment checks core.W001–W010 (feature 005, contracts/deploy-checks.md)."""

import pytest
from django.core.checks import run_checks
from django.test import override_settings

SECRET = "0x4AAAAAAArealSecretValue123456789"
GMAIL = "apps.notifications.backends.GmailAPIBackend"

GOOD = {
    "TURNSTILE_SECRET_KEY": SECRET,
    "TURNSTILE_VERIFIER": "apps.intake.turnstile.verify",
    "CORS_ALLOWED_ORIGINS": ["https://posgrado-fisi-crm.vercel.app"],
    "CORS_ALLOWED_ORIGIN_REGEXES": [],
    "ALLOWED_HOSTS": ["crm-backend-stg.onrender.com"],
    "PORTAL_BASE_URL": "https://posgrado-fisi-crm.vercel.app",
    "ASSISTANT_GEMINI_ENABLED": False,
    "ASSISTANT_GEMINI_APPROVED": False,
    "DEMO_ENVIRONMENT": True,
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    "EMAIL_ALLOWED_RECIPIENTS": [],
    "GMAIL_API_CLIENT_ID": "client-id-value",
    "GMAIL_API_CLIENT_SECRET": "client-secret-value",
    "GMAIL_API_REFRESH_TOKEN": "refresh-token-value",
    "TURNSTILE_DEMO_BYPASS": False,
}


def core_messages(deploy=True, **changes):
    with override_settings(**{**GOOD, **changes}):
        messages = run_checks(include_deployment_checks=deploy)
    return [m for m in messages if m.id and m.id.startswith("core.")]


def core_warnings(deploy=True, **changes):
    return [m for m in core_messages(deploy, **changes) if m.level >= 30]


def ids(messages):
    return {m.id for m in messages}


def test_good_settings_are_silent():
    assert core_warnings() == []


@pytest.mark.parametrize(
    ("check_id", "changes"),
    [
        ("core.W001", {"TURNSTILE_SECRET_KEY": ""}),
        ("core.W002", {"TURNSTILE_SECRET_KEY": "1x0000000000000000000000000000000AA"}),
        ("core.W002", {"TURNSTILE_SECRET_KEY": "2x0000000000000000000000000000000AA"}),
        ("core.W002", {"TURNSTILE_SECRET_KEY": "3x0000000000000000000000000000000AA"}),
        ("core.W003", {"TURNSTILE_VERIFIER": "apps.intake.turnstile.FakeVerifier"}),
        ("core.W004", {"CORS_ALLOWED_ORIGINS": [], "CORS_ALLOWED_ORIGIN_REGEXES": []}),
        ("core.W004", {"CORS_ALLOWED_ORIGINS": ["http://posgrado-fisi-crm.vercel.app"]}),
        ("core.W005", {"ALLOWED_HOSTS": []}),
        ("core.W005", {"ALLOWED_HOSTS": ["*"]}),
        ("core.W006", {"PORTAL_BASE_URL": "http://localhost:3000"}),
        ("core.W007", {"ASSISTANT_GEMINI_ENABLED": True, "ASSISTANT_GEMINI_APPROVED": False}),
        (
            "core.W008",
            {"EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend"},
        ),
        ("core.W008", {"EMAIL_BACKEND": GMAIL}),
        ("core.W009", {"EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend"}),
        (
            "core.W010",
            {
                "EMAIL_BACKEND": GMAIL,
                "EMAIL_ALLOWED_RECIPIENTS": ["team@x.pe"],
                "GMAIL_API_CLIENT_ID": "",
            },
        ),
        (
            "core.W010",
            {
                "EMAIL_BACKEND": GMAIL,
                "EMAIL_ALLOWED_RECIPIENTS": ["team@x.pe"],
                "GMAIL_API_CLIENT_SECRET": "",
            },
        ),
        (
            "core.W010",
            {
                "EMAIL_BACKEND": GMAIL,
                "EMAIL_ALLOWED_RECIPIENTS": ["team@x.pe"],
                "GMAIL_API_REFRESH_TOKEN": "",
            },
        ),
        ("core.W011", {"TURNSTILE_DEMO_BYPASS": True, "DEMO_ENVIRONMENT": False}),
    ],
)
def test_bad_setting_warns(check_id, changes):
    found = core_warnings(**changes)
    assert ids(found) == {check_id}
    for message in found:
        assert message.level == 30  # WARNING: fatal only with --fail-level WARNING
        text = f"{message.msg} {message.hint or ''}"
        for value in (*GOOD.values(), *changes.values()):
            if isinstance(value, str) and len(value) > 8 and "." not in value:
                assert value not in text


@pytest.mark.parametrize(
    "changes",
    [
        {"CORS_ALLOWED_ORIGINS": [], "CORS_ALLOWED_ORIGIN_REGEXES": [r"^https://x\.app$"]},
        {"ASSISTANT_GEMINI_ENABLED": True, "ASSISTANT_GEMINI_APPROVED": True},
        {"DEMO_ENVIRONMENT": False, "EMAIL_BACKEND": GMAIL},
        {"EMAIL_BACKEND": GMAIL, "EMAIL_ALLOWED_RECIPIENTS": ["team@x.pe"]},
        {"EMAIL_BACKEND": "django.core.mail.backends.dummy.EmailBackend"},
    ],
)
def test_good_variants_are_silent(changes):
    assert core_warnings(**changes) == []


def test_secret_values_never_appear_in_messages():
    found = core_warnings(
        TURNSTILE_SECRET_KEY="1x0000000000000000000000000000000AA",
        EMAIL_BACKEND=GMAIL,
        GMAIL_API_CLIENT_SECRET="",
    )
    text = " ".join(f"{m.msg} {m.hint or ''}" for m in found)
    assert "1x0000000000000000000000000000000AA" not in text
    assert "refresh-token-value" not in text
    assert "client-id-value" not in text


def test_checks_only_run_with_deploy_flag():
    assert core_warnings(deploy=False, TURNSTILE_SECRET_KEY="", ALLOWED_HOSTS=["*"]) == []


def test_demo_bypass_replaces_turnstile_warnings_with_a_notice():
    messages = core_messages(TURNSTILE_DEMO_BYPASS=True, TURNSTILE_SECRET_KEY="")
    assert [(m.id, m.level) for m in messages] == [("core.I001", 20)]  # INFO: not fatal
    assert "bypass" in messages[0].msg.lower()


def test_demo_bypass_outside_demo_keeps_turnstile_warnings():
    found = core_warnings(
        TURNSTILE_DEMO_BYPASS=True, DEMO_ENVIRONMENT=False, TURNSTILE_SECRET_KEY=""
    )
    assert ids(found) == {"core.W001", "core.W011"}
