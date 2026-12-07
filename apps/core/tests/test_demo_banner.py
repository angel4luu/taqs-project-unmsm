"""The admin clearly labels disposable demo environments."""

import pytest
from django.test import override_settings

from apps.accounts.tests.factories import UserFactory

BANNER = "Entorno de demostración: los datos son ficticios. No registre datos personales reales."


@pytest.mark.django_db
@pytest.mark.parametrize("enabled", [True, False])
def test_demo_banner_on_admin_login_and_index(client, enabled):
    with override_settings(DEMO_ENVIRONMENT=enabled):
        login = client.get("/gestion/login/")
        assert login.status_code == 200

        client.force_login(UserFactory(is_superuser=True, is_staff=True))
        index = client.get("/gestion/")
        assert index.status_code == 200

    for response in (login, index):
        html = response.content.decode()
        if enabled:
            assert BANNER in html
            assert 'id="demo-environment-banner"' in html
        else:
            assert "Entorno de demostración" not in html
            assert 'id="demo-environment-banner"' not in html
