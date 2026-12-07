"""Public chat endpoint (T019): anonymous answers with the exact widget shape."""

import re

import pytest

from apps.ia.services import INVITATION, MAX_WORDS

pytestmark = pytest.mark.django_db

CHAT = "/api/v1/ia/chat/"


def ask(client, *messages, **headers):
    conversation = [{"role": role, "content": content} for role, content in messages]
    return client.post(
        CHAT, {"messages": conversation}, content_type="application/json", headers=headers
    )


def assert_good_answer(response, source):
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"respuesta", "fuente"}
    assert body["fuente"] == source
    assert len(body["respuesta"].split()) <= MAX_WORDS
    assert body["respuesta"].rstrip().endswith(INVITATION)
    return body["respuesta"]


def test_anonymous_question_gets_a_faq_answer_while_gemini_is_off(client):
    answer = assert_good_answer(ask(client, ("user", "¿Qué maestrías ofrecen?")), "faq")

    assert re.search(r"[áéíóúñ¿]|programa|admisión", answer)


def test_validated_model_answer_is_returned_as_llm(client, fake_provider):
    fake_provider.answer = (
        "La Maestría en Inteligencia Artificial es un programa de la Unidad de Posgrado "
        "de la FISI y se dicta en modalidad semipresencial."
    )

    answer = assert_good_answer(ask(client, ("user", "¿Qué maestrías ofrecen?")), "llm")

    assert answer.startswith("La Maestría en Inteligencia Artificial")


def test_follow_up_sends_the_whole_conversation_in_order(client, fake_provider):
    ask(
        client,
        ("user", "¿Qué requisitos piden para la maestría?"),
        ("assistant", "Piden la constancia SUNEDU del grado de Bachiller."),
        ("user", "¿y para el doctorado?"),
    )

    [call] = fake_provider.calls
    assert [(m.role, m.content) for m in call["messages"]] == [
        ("user", "¿Qué requisitos piden para la maestría?"),
        ("assistant", "Piden la constancia SUNEDU del grado de Bachiller."),
        ("user", "¿y para el doctorado?"),
    ]


def test_model_answer_with_an_invented_fee_is_replaced(client, fake_provider):
    fake_provider.answer = "La maestría cuesta S/ 12 500 en total y la inscripción S/ 350."

    assert_good_answer(ask(client, ("user", "¿Cuánto cuesta la maestría?")), "faq")


def test_off_topic_model_answer_is_replaced(client, fake_provider):
    fake_provider.answer = "La capital de Francia es París y tiene muchos museos famosos."

    assert_good_answer(ask(client, ("user", "¿Cuál es la capital de Francia?")), "faq")


def test_non_spanish_model_answer_is_replaced(client, fake_provider):
    fake_provider.answer = "The master's program in artificial intelligence is offered online."

    assert_good_answer(ask(client, ("user", "¿Qué maestrías ofrecen?")), "faq")


def test_long_model_answer_is_replaced(client, fake_provider):
    fake_provider.answer = "La maestría de posgrado " + "es muy buena para ti " * 40

    assert_good_answer(ask(client, ("user", "¿Qué maestrías ofrecen?")), "faq")


def test_off_topic_question_without_provider_offers_admission_topics(client):
    answer = assert_good_answer(ask(client, ("user", "¿Quién ganó el partido de ayer?")), "faq")

    assert "admisión" in answer


def test_system_instruction_carries_the_public_knowledge(client, fake_provider, active_program):
    ask(client, ("user", "¿Qué maestrías ofrecen?"))

    system = fake_provider.calls[0]["system"]
    assert active_program.name in system
    assert "español" in system


def test_stale_staff_token_is_ignored(client):
    response = ask(client, ("user", "Hola"), Authorization="Bearer expired.token.value")

    assert_good_answer(response, "faq")


def test_answer_is_not_cached(client):
    response = ask(client, ("user", "Hola"))

    assert response.status_code == 200
    assert "no-store" in response.headers.get("Cache-Control", "")
