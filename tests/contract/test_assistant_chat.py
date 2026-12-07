"""Real chat responses match the generated OpenAPI schema (T019, R19)."""

import pytest

from tests.contract.openapi import assert_matches_schema

pytestmark = pytest.mark.django_db

CHAT = "/api/v1/ia/chat/"
QUESTION = {"messages": [{"role": "user", "content": "¿Qué requisitos piden?"}]}


def test_faq_answer_matches_the_schema(client):
    response = client.post(CHAT, QUESTION, content_type="application/json")

    assert response.status_code == 200
    assert response.json()["fuente"] == "faq"
    assert_matches_schema(response)


def test_llm_answer_matches_the_schema(client, settings):
    from apps.ia.tests import fakes

    fakes.ACTIVE = fakes.FakeProvider()
    settings.ASSISTANT_PROVIDER = fakes.FACTORY_PATH
    try:
        response = client.post(CHAT, QUESTION, content_type="application/json")
    finally:
        fakes.ACTIVE = None

    assert response.json()["fuente"] == "llm"
    assert_matches_schema(response)


def test_validation_error_matches_the_schema(client):
    response = client.post(CHAT, {"messages": []}, content_type="application/json")

    assert response.status_code == 400
    assert_matches_schema(response)


def test_throttled_response_matches_the_schema(client, settings):
    rates = dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], assistant_minute="1/min")
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": rates}
    client.post(CHAT, QUESTION, content_type="application/json")

    response = client.post(CHAT, QUESTION, content_type="application/json")

    assert response.status_code == 429
    assert_matches_schema(response)


def test_unavailable_response_matches_the_schema(client):
    from unittest import mock

    from django.core.cache import cache
    from django.db import DatabaseError

    with mock.patch.object(cache, "add", side_effect=DatabaseError("down")):
        response = client.post(CHAT, QUESTION, content_type="application/json")

    assert response.status_code == 503
    assert_matches_schema(response)
