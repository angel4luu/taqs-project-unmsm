"""Lead read queries (R8)."""

from datetime import timedelta

import pytest
from django.http import Http404
from django.utils import timezone

from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.leads.selectors import get_lead, leads_for_cycle
from apps.leads.tests.factories import FollowUpNoteFactory, LeadFactory, StageTransitionFactory

pytestmark = pytest.mark.django_db


def test_leads_for_cycle_defaults_to_the_current_cycle(current_cycle):
    mine = LeadFactory(cycle=current_cycle)
    LeadFactory(cycle=AdmissionCycleFactory(code="2026-II"))

    assert list(leads_for_cycle()) == [mine]


def test_leads_for_cycle_accepts_a_code(current_cycle):
    LeadFactory(cycle=current_cycle)
    other = LeadFactory(cycle=AdmissionCycleFactory(code="2026-II"))

    assert list(leads_for_cycle("2026-II")) == [other]


def test_an_unknown_cycle_has_no_leads(current_cycle):
    LeadFactory(cycle=current_cycle)

    assert list(leads_for_cycle("1999-I")) == []


def test_leads_are_newest_first(current_cycle):
    old = LeadFactory(cycle=current_cycle)
    new = LeadFactory(cycle=current_cycle)
    type(old).objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=1))

    assert list(leads_for_cycle()) == [new, old]


def test_notes_and_transitions_are_newest_first():
    lead = LeadFactory()
    notes = [FollowUpNoteFactory(lead=lead, body=f"n{i}") for i in range(3)]
    steps = [StageTransitionFactory(lead=lead) for _ in range(3)]

    found = get_lead(lead.public_id)

    assert list(found.notes.all()) == notes[::-1]
    assert list(found.transitions.all()) == steps[::-1]


def test_get_lead_raises_not_found_for_an_unknown_code():
    with pytest.raises(Http404):
        get_lead("PG-222222")


def test_listing_50_leads_takes_three_queries(current_cycle, django_assert_num_queries):
    for _ in range(50):
        lead = LeadFactory(cycle=current_cycle)
        FollowUpNoteFactory(lead=lead)
        StageTransitionFactory(lead=lead)

    with django_assert_num_queries(3):
        leads = list(leads_for_cycle())
        for lead in leads:
            _ = (lead.prospect.first_name, lead.program and lead.program.code)
            _ = (list(lead.notes.all()), list(lead.transitions.all()))
    assert len(leads) == 50
