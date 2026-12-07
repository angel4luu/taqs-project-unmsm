"""Production settings on Render (feature 005): host name and health-check redirect exemption."""

import json
import os
import subprocess
import sys

from django.conf import settings

PROBE = (
    "import json, re; from config.settings import production as p; "
    "print(json.dumps({'hosts': p.ALLOWED_HOSTS, "
    "'live': any(re.search(x, 'health/live') for x in p.SECURE_REDIRECT_EXEMPT), "
    "'ready': any(re.search(x, 'health/ready') for x in p.SECURE_REDIRECT_EXEMPT), "
    "'api': any(re.search(x, 'api/v1/leads/') for x in p.SECURE_REDIRECT_EXEMPT)}))"
)


def load_production(**extra):
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"RENDER_EXTERNAL_HOSTNAME", "ALLOWED_HOSTS"}
    }
    env.update(
        DJANGO_SECRET_KEY="test-secret-key-for-production-settings-0123456789",
        DATABASE_URL=os.environ.get("DATABASE_URL", "postgres://u:p@localhost/db"),
        ALLOWED_HOSTS="api.example.org",
        **extra,
    )
    out = subprocess.run(
        [sys.executable, "-c", PROBE],
        env=env,
        cwd=settings.BASE_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_render_hostname_is_allowed():
    result = load_production(RENDER_EXTERNAL_HOSTNAME="crm-backend-stg.onrender.com")
    assert result["hosts"] == ["api.example.org", "crm-backend-stg.onrender.com"]


def test_hosts_unchanged_off_render():
    assert load_production()["hosts"] == ["api.example.org"]


def test_health_checks_are_exempt_from_https_redirect():
    result = load_production()
    assert result["live"] and result["ready"]
    assert not result["api"]
