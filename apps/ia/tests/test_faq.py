"""Deterministic FAQ answers (T030), grounded in the same public knowledge snapshot."""

import datetime

import pytest

from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.ia.faq import INVITATION, faq_answer
from apps.ia.models import Topic
from apps.ia.selectors import public_knowledge
from apps.ia.services import MAX_WORDS

pytestmark = pytest.mark.django_db


def answer(*questions):
    """FAQ answer for a conversation of visitor questions (assistant turns in between)."""
    messages = []
    for question in questions:
        if messages:
            messages.append({"role": "assistant", "content": "Respuesta anterior."})
        messages.append({"role": "user", "content": question})
    text = faq_answer(messages, public_knowledge())
    assert text.endswith(INVITATION)
    assert len(text.split()) <= MAX_WORDS
    return text


@pytest.fixture
def facts(admission_fact):
    admission_fact(
        topic=Topic.REQUIREMENTS,
        title="Requisitos para maestría",
        body="Para maestría se pide la constancia SUNEDU del grado de Bachiller.",
    )
    admission_fact(
        topic=Topic.REQUIREMENTS,
        title="Requisitos para doctorado",
        # The real wording mentions "Maestro", which must not make it a maestría fact.
        body="Para doctorado se pide el grado de Maestro, un proyecto de investigación y "
        "constancia de idioma.",
    )
    admission_fact(
        topic=Topic.MODALITY,
        title="Modalidad",
        body="Las maestrías se dictan en modalidad semipresencial.",
    )
    admission_fact(
        topic=Topic.COST_POLICY,
        title="Pago de inscripción",
        body="El pago de inscripción se hace mediante SanMarket-UNMSM.",
    )
    admission_fact(
        topic=Topic.ADMISSION_STEPS,
        title="Pasos",
        body="La postulación sigue ocho pasos, desde consultar el cronograma hasta los resultados.",
    )


def test_greeting():
    text = answer("Hola, buenas tardes")

    assert text.startswith("¡Hola!")
    assert "admisión" in text


def test_programs_list_the_active_catalog(active_program, inactive_program):
    text = answer("¿Qué programas ofrecen?")

    assert active_program.name in text
    assert inactive_program.name not in text


def test_doctorate_question_lists_only_doctorates():
    text = answer("¿Qué doctorados tienen?")

    assert "Doctorado" in text
    assert "Maestría en Ciberseguridad" not in text


def test_a_named_program_gets_its_description(active_program):
    text = answer("Cuéntame sobre la Maestría de Prueba en Datos")

    assert active_program.description in text


def test_requirements_by_degree(facts):
    master = answer("¿Qué requisitos piden para la maestría?")
    doctorate = answer("¿Qué documentos necesito para el doctorado?")

    assert "Bachiller" in master and "proyecto de investigación" not in master
    assert "proyecto de investigación" in doctorate and "Bachiller" not in doctorate


def test_follow_up_reuses_the_earlier_topic(facts):
    text = answer("¿Qué requisitos piden para la maestría?", "¿y para el doctorado?")

    assert "proyecto de investigación" in text
    assert "Bachiller" not in text


def test_modality_and_schedules(facts):
    assert "semipresencial" in answer("¿Las clases son presenciales o virtuales?")


def test_cost_policy_never_invents_an_amount(facts):
    text = answer("¿Cuánto cuesta la maestría?")

    assert "SanMarket" in text
    assert "monto exacto" in text
    assert text.count("monto") == 1


def test_cost_says_no_amount_only_once(admission_fact):
    admission_fact(
        topic=Topic.COST_POLICY,
        title="Pago",
        body="La página no publica el monto de inscripción ni el costo del programa.",
    )

    assert answer("¿Cuánto cuesta?").count("monto") == 1


def test_admission_steps(facts):
    assert "ocho pasos" in answer("¿Cómo postulo? ¿Cuáles son los pasos?")


def test_dates_without_a_current_cycle(no_current_cycle):
    assert "se publicarán pronto" in answer("¿Hasta cuándo hay inscripciones?")


def test_demo_dates_are_labelled():
    text = answer("¿Cuándo son las inscripciones?")

    assert "demostración" in text


def test_unverified_dates_are_withheld(no_current_cycle):
    AdmissionCycleFactory(
        code="2027-II",
        registration_opens=datetime.date(2027, 1, 10),
        registration_closes=datetime.date(2027, 3, 20),
        is_current=True,
    )

    text = answer("¿Cuál es el cronograma de inscripción?")

    assert "10 de enero" not in text
    assert "no hay fechas verificadas" in text


@pytest.mark.parametrize(
    "question",
    [
        "¿Quiénes son los profesores de la maestría?",
        "¿Hay becas para el doctorado?",
        "¿Cuál es el horario exacto de clases?",
    ],
)
def test_unknown_facts_are_admitted(question):
    text = answer(question)

    assert "no tengo" in text.lower()


def test_missing_topic_facts_are_admitted():
    assert "no tengo" in answer("¿Qué requisitos piden?").lower()


def test_application_status_cannot_be_looked_up():
    text = answer("¿Ya revisaron mi postulación?")

    assert "no puedo consultar" in text.lower()


def test_off_topic_offers_the_admission_topics():
    text = answer("¿Quién ganó el partido de ayer?")

    assert "solo puedo ayudarte" in text.lower()
