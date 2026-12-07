"""`public_knowledge()` (T017): catalog programs, verified dates and approved facts only."""

import datetime

import pytest

from apps.catalog.models import AdmissionCycle, Program
from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.ia.models import Topic
from apps.ia.selectors import MAX_PROMPT_CHARS, CycleStatus, public_knowledge

pytestmark = pytest.mark.django_db

OPENS = datetime.date(2027, 1, 10)
CLOSES = datetime.date(2027, 3, 20)


@pytest.fixture
def official_cycle(no_current_cycle):
    """A current cycle that is not configured as demo data."""
    return AdmissionCycleFactory(
        code="2027-II", registration_opens=OPENS, registration_closes=CLOSES, is_current=True
    )


def schedule_fact(admission_fact, **fields):
    values = {
        "topic": Topic.SCHEDULE,
        "title": "Cronograma 2027-II",
        "body": "Cronograma oficial de inscripciones.",
        "cycle_code": "2027-II",
        "registration_opens": OPENS,
        "registration_closes": CLOSES,
    }
    values.update(fields)
    return admission_fact(**values)


def test_only_active_programs_are_included(active_program, inactive_program):
    codes = {program.code for program in public_knowledge().programs}

    assert active_program.code in codes
    assert inactive_program.code not in codes
    assert codes == set(Program.objects.filter(active=True).values_list("code", flat=True))


def test_program_fields_are_the_public_ones(active_program):
    [program] = [p for p in public_knowledge().programs if p.code == active_program.code]

    assert program.name == active_program.name
    assert program.degree == "Maestría"
    assert program.area == active_program.area
    assert program.description == active_program.description


def test_no_current_cycle_means_no_dates(no_current_cycle):
    knowledge = public_knowledge()

    assert knowledge.cycle is None
    assert "se publicarán pronto" in knowledge.prompt_text()


def test_seeded_demo_cycle_is_labelled_demo(settings):
    settings.ASSISTANT_DEMO_CYCLE_CODES = ["2027-I"]
    seeded = AdmissionCycle.objects.get(is_current=True)

    cycle = public_knowledge().cycle

    assert (cycle.code, cycle.status) == (seeded.code, CycleStatus.DEMO)
    assert (cycle.opens, cycle.closes) == (seeded.registration_opens, seeded.registration_closes)
    assert "demostración" in public_knowledge().prompt_text()


def test_unverified_cycle_dates_are_withheld(official_cycle):
    cycle = public_knowledge().cycle

    assert cycle.status == CycleStatus.UNVERIFIED
    assert cycle.opens is None and cycle.closes is None
    text = public_knowledge().prompt_text()
    assert "10 de enero" not in text and "20 de marzo" not in text
    assert "no hay fechas verificadas" in text


def test_matching_approved_schedule_fact_makes_dates_official(official_cycle, admission_fact):
    schedule_fact(admission_fact)

    cycle = public_knowledge().cycle

    assert cycle.status == CycleStatus.OFFICIAL
    assert (cycle.opens, cycle.closes) == (OPENS, CLOSES)


@pytest.mark.parametrize(
    "fields",
    [
        {"cycle_code": "2026-II"},
        {"registration_opens": datetime.date(2027, 1, 11)},
        {"registration_closes": datetime.date(2027, 3, 21)},
        {"approved": False},
        {"active": False},
    ],
)
def test_mismatched_or_unapproved_schedule_facts_are_ignored(
    official_cycle, admission_fact, fields
):
    schedule_fact(admission_fact, title="Cronograma", **fields)

    knowledge = public_knowledge()

    assert knowledge.cycle.status == CycleStatus.UNVERIFIED
    assert "Cronograma" not in {fact.title for fact in knowledge.facts}


def test_schedule_fact_without_a_cycle_is_excluded(official_cycle, admission_fact):
    admission_fact(topic=Topic.SCHEDULE, title="Cronograma general")

    assert "Cronograma general" not in {fact.title for fact in public_knowledge().facts}


def test_catalog_date_edit_invalidates_the_match_on_the_next_read(official_cycle, admission_fact):
    schedule_fact(admission_fact)
    assert public_knowledge().cycle.status == CycleStatus.OFFICIAL

    official_cycle.registration_closes = datetime.date(2027, 3, 31)
    official_cycle.save()

    assert public_knowledge().cycle.status == CycleStatus.UNVERIFIED


def test_catalog_program_edit_appears_on_the_next_read(active_program):
    active_program.name = "Maestría Renombrada"
    active_program.save()

    assert "Maestría Renombrada" in public_knowledge().prompt_text()


def test_prompt_is_bounded(admission_fact):
    for n in range(40):
        admission_fact(title=f"Hecho {n}", body="x" * 2000)

    knowledge = public_knowledge()

    assert len(knowledge.prompt_text()) <= MAX_PROMPT_CHARS
    # Programs always fit; facts are dropped once the budget is used.
    assert knowledge.programs
    assert len(knowledge.facts) < 40


def test_prompt_contains_no_staff_data(admission_fact, director):
    admission_fact()

    text = public_knowledge().prompt_text()

    assert director.email not in text
    assert director.display_name not in text
