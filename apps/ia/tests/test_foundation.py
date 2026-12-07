"""Phase 2 checkpoint: route wiring, provider gate and fixtures. US1 replaces the stub check."""

import pytest

from apps.ia import providers
from apps.ia.tests.fakes import FakeProvider

CHAT = "/api/v1/ia/chat/"
QUESTION = {"messages": [{"role": "user", "content": "¿Qué maestrías ofrecen?"}]}


@pytest.mark.django_db
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer expired.or.malformed"}])
def test_stub_route_is_anonymous_and_uses_the_error_envelope(client, headers):
    response = client.post(CHAT, QUESTION, content_type="application/json", headers=headers)

    # Never 401, even with a stale staff token: the route has no authentication classes.
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "service_unavailable"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_provider_is_disabled_by_default():
    assert providers.gemini_allowed() is False
    assert providers.get_provider() is None


@pytest.mark.parametrize(
    ("key", "enabled", "approved"),
    [("", True, True), ("k", False, True), ("k", True, False)],
)
def test_every_gate_is_required(settings, key, enabled, approved):
    settings.GEMINI_API_KEY = key
    settings.ASSISTANT_GEMINI_ENABLED = enabled
    settings.ASSISTANT_GEMINI_APPROVED = approved

    assert providers.gemini_allowed() is False
    assert providers.get_provider() is None


def test_all_gates_open_still_reach_no_network_before_t024(settings):
    settings.GEMINI_API_KEY = "k"
    settings.ASSISTANT_GEMINI_ENABLED = True
    settings.ASSISTANT_GEMINI_APPROVED = True

    assert providers.gemini_allowed() is True
    assert providers.default_provider() is None


def test_fake_provider_records_calls(fake_provider):
    provider = providers.get_provider()
    message = providers.ProviderMessage("user", "Hola")

    result = provider.generate(system="reglas", messages=[message])

    assert provider is fake_provider
    assert result.text == fake_provider.answer
    assert fake_provider.calls == [{"system": "reglas", "messages": [message]}]


def test_fake_provider_can_fail():
    fake = FakeProvider(error=providers.ProviderTimeout())

    with pytest.raises(providers.ProviderTimeout):
        fake.generate(system="", messages=[])


def test_catalog_fixtures(active_program, inactive_program, no_current_cycle, director, personal):
    from apps.catalog.models import AdmissionCycle

    assert active_program.active and not inactive_program.active
    assert not AdmissionCycle.objects.filter(is_current=True).exists()
    assert director.groups.filter(name="Director").exists()
    assert personal.groups.filter(name="Personal UPG").exists()
