"""The lead facts query behind predictions (feature 002, data-model §2.2, T020)."""

import dataclasses
import datetime as dt

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.ia.features import LeadFacts
from apps.ia.predictions import prediction_facts
from apps.leads.domain import NoteKind
from apps.leads.models import FollowUpNote, Lead
from apps.leads.tests.factories import FollowUpNoteFactory, LeadFactory, ProspectFactory

pytestmark = pytest.mark.django_db


def note(lead, kind, at):
    created = FollowUpNoteFactory(lead=lead, kind=kind)
    FollowUpNote.objects.filter(pk=created.pk).update(created_at=at)


def test_one_entry_per_lead_of_the_cycle_only(current_cycle):
    mine = LeadFactory.create_batch(3)
    LeadFactory(cycle=AdmissionCycleFactory())

    result = prediction_facts(current_cycle)

    assert sorted(f.public_id for f in result) == sorted(lead.public_id for lead in mine)


def test_facts_carry_the_feature_inputs(current_cycle):
    lead = LeadFactory(
        program=None,
        message="  ",
        prospect=ProspectFactory(promo_opt_in=True),
        first_contacted_at=dt.datetime(2026, 11, 2, tzinfo=dt.UTC),
    )
    created = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    Lead.objects.filter(pk=lead.pk).update(created_at=created)
    note(lead, NoteKind.WHATSAPP, created + dt.timedelta(days=1))
    note(lead, NoteKind.CALL, created + dt.timedelta(days=13))
    note(lead, NoteKind.EMAIL, created + dt.timedelta(days=15))  # after the window
    note(lead, NoteKind.NOTE, created + dt.timedelta(days=2))  # internal

    (facts,) = prediction_facts(current_cycle)

    assert facts.program_code is None
    assert facts.has_message is False
    assert facts.promo_opt_in is True
    assert facts.created_at == created
    assert facts.first_contacted_at == lead.first_contacted_at
    assert facts.contact_times == (created + dt.timedelta(days=1), created + dt.timedelta(days=13))
    assert facts.stage == lead.stage
    assert facts.channel == lead.channel


def test_message_with_text_and_program_code(current_cycle):
    lead = LeadFactory(message="Quiero información")

    (facts,) = prediction_facts(current_cycle)

    assert facts.has_message is True
    assert facts.program_code == lead.program.code


def test_constant_number_of_queries(current_cycle):
    for lead in LeadFactory.create_batch(50):
        FollowUpNoteFactory(lead=lead, kind=NoteKind.WHATSAPP)

    with CaptureQueriesContext(connection) as queries:
        prediction_facts(current_cycle)

    assert len(queries) <= 2


def test_facts_hold_no_personal_data():
    names = {field.name for field in dataclasses.fields(LeadFacts)}

    assert not names & {"first_name", "last_name", "email", "phone", "message", "dni"}
