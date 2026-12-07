"""Output guard on real Gemini formatting (found in the first live run, 2026-12-06)."""

import pytest

from apps.ia.faq import INVITATION
from apps.ia.selectors import public_knowledge
from apps.ia.services import RULES, guard_answer

pytestmark = pytest.mark.django_db

LIST_ANSWER = (
    "Ofrecemos dos doctorados en la Unidad de Posgrado:\n"
    "1. **Doctorado en Deep Tech**: programa multidisciplinario (modalidad semipresencial).\n"
    "2. **Doctorado en Ingeniería de Sistemas**: enfocado en investigación original.\n\n"
    "No tengo información exacta sobre montos. Te invito a dejar tus datos en el formulario "
    '"Quiero información" para recibir más detalles.'
)


def test_numbered_lists_are_accepted_and_markdown_is_removed():
    answer = guard_answer(LIST_ANSWER, public_knowledge())

    assert answer is not None
    assert "**" not in answer
    assert "1. Doctorado en Deep Tech" in answer


def test_the_model_invitation_is_replaced_by_the_single_standard_one():
    answer = guard_answer(LIST_ANSWER, public_knowledge())

    assert answer.endswith(INVITATION)
    assert answer.count("formulario") == 1
    assert "para recibir más detalles" not in answer


def test_numbers_inside_sentences_are_still_checked():
    text = "La maestría de posgrado dura 1 año y medio en la FISI."

    assert guard_answer(text, public_knowledge()) is None


def test_markdown_headings_are_removed():
    text = "## Requisitos\nPara la maestría de posgrado se pide la constancia SUNEDU."

    answer = guard_answer(text, public_knowledge())

    assert answer is not None and "#" not in answer


def test_the_instruction_tells_the_model_not_to_write_the_invitation():
    assert "no escribas la invitación" in RULES.lower()


DEMO_LABEL_TEXT = "demostración"


def test_demo_dates_without_their_label_get_it_added(settings):
    settings.ASSISTANT_DEMO_CYCLE_CODES = ["2027-I"]
    knowledge = public_knowledge()
    opens = knowledge.cycle.opens
    from apps.ia.selectors import spanish_date

    text = f"Las inscripciones del proceso de admisión 2027-I empiezan el {spanish_date(opens)}."

    answer = guard_answer(text, knowledge)

    assert answer is not None
    assert DEMO_LABEL_TEXT in answer
    assert answer.endswith(INVITATION)


def test_demo_dates_already_labelled_are_left_alone(settings):
    settings.ASSISTANT_DEMO_CYCLE_CODES = ["2027-I"]
    knowledge = public_knowledge()
    from apps.ia.selectors import spanish_date

    text = (
        f"Las inscripciones de admisión empiezan el {spanish_date(knowledge.cycle.opens)} "
        "(fechas de demostración, no oficiales)."
    )

    assert guard_answer(text, knowledge).count(DEMO_LABEL_TEXT) == 1


def test_answers_without_dates_get_no_demo_label():
    answer = guard_answer(
        "Para la maestría de posgrado se pide la constancia SUNEDU.", public_knowledge()
    )

    assert DEMO_LABEL_TEXT not in answer
