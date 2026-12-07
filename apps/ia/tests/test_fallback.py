"""Fallback to the FAQ (T032): every provider failure still answers, from the FAQ."""

import time
from decimal import Decimal
from unittest import mock

import pytest

from apps.ia.models import AssistantUsage
from apps.ia.providers import ProviderError, ProviderTimeout

pytestmark = pytest.mark.django_db

CHAT = "/api/v1/ia/chat/"
QUESTION = {"messages": [{"role": "user", "content": "¿Qué maestrías ofrecen?"}]}
SECRET = "detalle-interno-del-proveedor"


def ask(client):
    response = client.post(CHAT, QUESTION, content_type="application/json")
    assert response.status_code == 200
    return response


def usage():
    return AssistantUsage.objects.get()


@pytest.mark.parametrize(
    "gates",
    [
        {"GEMINI_API_KEY": ""},
        {"ASSISTANT_GEMINI_ENABLED": False},
        {"ASSISTANT_GEMINI_APPROVED": False},
    ],
)
def test_closed_gates_answer_from_the_faq_without_any_network(client, settings, gates):
    settings.GEMINI_API_KEY = "k"
    settings.ASSISTANT_GEMINI_ENABLED = True
    settings.ASSISTANT_GEMINI_APPROVED = True
    for name, value in gates.items():
        setattr(settings, name, value)

    with mock.patch("apps.ia.providers.urlopen", side_effect=AssertionError("network")):
        response = ask(client)

    assert response.json()["fuente"] == "faq"


@pytest.mark.parametrize(
    ("error", "counter"),
    [
        (ProviderTimeout(SECRET), "timeout_count"),
        (ProviderError(SECRET), "error_count"),
        (RuntimeError(SECRET), "error_count"),
    ],
)
def test_provider_failures_fall_back(client, fake_provider, error, counter):
    fake_provider.error = error

    response = ask(client)

    assert response.json()["fuente"] == "faq"
    assert SECRET not in response.content.decode()
    assert getattr(usage(), counter) == 1
    assert usage().faq_count == 1


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "The program is offered online for working professionals in Lima.",
        "La capital de Francia es París y tiene muchos museos famosos.",
    ],
)
def test_unusable_output_falls_back(client, fake_provider, answer):
    fake_provider.answer = answer

    assert ask(client).json()["fuente"] == "faq"
    assert usage().error_count == 1


def test_cap_exhaustion_falls_back_without_calling_the_provider(client, fake_provider, settings):
    settings.ASSISTANT_MONTHLY_CAP_USD = Decimal("0")

    response = ask(client)

    assert response.json()["fuente"] == "faq"
    assert fake_provider.calls == []
    assert usage().cap_reached_at is not None


def test_success_is_counted_and_settled(client, fake_provider):
    response = ask(client)

    assert response.json()["fuente"] == "llm"
    row = usage()
    assert row.llm_count == 1
    assert row.reserved_usd == Decimal("0")
    assert row.spent_usd > 0


def test_failed_call_keeps_its_reservation(client, fake_provider):
    fake_provider.error = ProviderTimeout()

    ask(client)

    assert usage().reserved_usd > 0


@pytest.mark.slow
def test_faq_path_answers_within_one_second(client):
    ask(client)  # warm-up
    started = time.perf_counter()

    ask(client)

    assert time.perf_counter() - started < 1.0
