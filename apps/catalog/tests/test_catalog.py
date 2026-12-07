"""Seeded catalog and the single current cycle."""

import datetime

import pytest
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction

from apps.catalog.models import AdmissionCycle, Program
from apps.catalog.selectors import get_current_cycle
from apps.catalog.services import set_current_cycle

from .factories import AdmissionCycleFactory, ProgramFactory

pytestmark = pytest.mark.django_db


def test_seed_creates_exactly_the_seven_programs():
    codes = set(Program.objects.values_list("code", flat=True))

    assert codes == {"mgti", "msw", "mia", "madi", "mcs", "dis", "ddt"}
    mia = Program.objects.get(code="mia")
    assert mia.name == "Maestría en Inteligencia Artificial"
    assert mia.short_name == "Inteligencia Artificial"
    assert (mia.degree, mia.area, mia.active) == ("maestria", "IA", True)
    assert mia.description
    doctorates = Program.objects.filter(degree="doctorado").values_list("code", flat=True)
    assert set(doctorates) == {"dis", "ddt"}


def test_seed_creates_the_role_groups():
    assert set(Group.objects.values_list("name", flat=True)) == {"Director", "Personal UPG"}


def test_seed_creates_the_current_cycle():
    cycle = AdmissionCycle.objects.get()

    assert (cycle.code, cycle.is_current) == ("2027-I", True)
    assert get_current_cycle() == cycle


def test_director_group_can_manage_but_not_delete_the_catalog():
    director = Group.objects.get(name="Director")

    catalog = director.permissions.filter(content_type__app_label="catalog")
    assert set(catalog.values_list("codename", flat=True)) == {
        f"{action}_{model}"
        for action in ("add", "change", "view")
        for model in ("program", "admissioncycle")
    }
    assert not Group.objects.get(name="Personal UPG").permissions.exists()


def test_a_second_current_cycle_is_rejected():
    with pytest.raises(IntegrityError), transaction.atomic():
        AdmissionCycleFactory(is_current=True)


def test_set_current_cycle_leaves_exactly_one_current_cycle():
    first = get_current_cycle()
    second = AdmissionCycleFactory()

    set_current_cycle(second)

    assert list(AdmissionCycle.objects.filter(is_current=True)) == [second]
    assert second.is_current
    set_current_cycle(first)
    set_current_cycle(first)
    assert list(AdmissionCycle.objects.filter(is_current=True)) == [first]


def test_registration_cannot_close_before_it_opens():
    with pytest.raises(IntegrityError), transaction.atomic():
        AdmissionCycleFactory(
            registration_opens=datetime.date(2027, 3, 2),
            registration_closes=datetime.date(2027, 3, 1),
        )


def test_registration_may_open_and_close_the_same_day():
    day = datetime.date(2027, 3, 1)

    assert AdmissionCycleFactory(registration_opens=day, registration_closes=day).pk


def test_program_code_is_unique():
    with pytest.raises(IntegrityError), transaction.atomic():
        ProgramFactory(code="mia")


def test_orientacion_is_a_reserved_program_code():
    with pytest.raises(IntegrityError), transaction.atomic():
        ProgramFactory(code="orientacion")
