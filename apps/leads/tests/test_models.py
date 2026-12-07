"""Database rules of the lead data model (data-model.md)."""

import pytest
from django.db import IntegrityError, transaction

from apps.catalog.tests.factories import ProgramFactory
from apps.leads.models import FollowUpNote, StageTransition

from .factories import (
    FollowUpNoteFactory,
    LeadFactory,
    ProspectFactory,
    StageTransitionFactory,
)

pytestmark = pytest.mark.django_db


def assert_rejected(make):
    with pytest.raises(IntegrityError), transaction.atomic():
        make()


def test_prospect_needs_an_email_or_a_phone():
    assert_rejected(lambda: ProspectFactory(email_normalized=None, phone_e164=None))


@pytest.mark.parametrize("missing", ["email_normalized", "phone_e164"])
def test_prospect_may_have_only_one_contact(missing):
    assert ProspectFactory(**{missing: None}).pk


@pytest.mark.parametrize(
    ("field", "value"),
    [("email_normalized", "ana@example.test"), ("phone_e164", "+51987654321")],
)
def test_contact_is_unique(field, value):
    ProspectFactory(**{field: value})

    assert_rejected(lambda: ProspectFactory(**{field: value}))


@pytest.mark.parametrize("field", ["email_normalized", "phone_e164"])
def test_missing_contacts_do_not_collide(field):
    ProspectFactory(**{field: None})

    assert ProspectFactory(**{field: None}).pk


def test_lost_lead_needs_a_loss_reason():
    assert_rejected(lambda: LeadFactory(stage="lost", loss_reason=None))


def test_open_lead_cannot_have_a_loss_reason():
    assert_rejected(lambda: LeadFactory(stage="contacted", loss_reason="cost"))


def test_lost_lead_with_a_reason_is_valid():
    assert LeadFactory(stage="lost", loss_reason="cost").pk


def test_lead_defaults():
    lead = LeadFactory()

    assert (lead.stage, lead.preferred_contact, lead.possible_duplicate) == (
        "new",
        "whatsapp",
        False,
    )


def test_transition_is_not_a_correction_by_default():
    """FR-018: reports exclude corrections, so a normal move must not be marked as one."""
    transition = StageTransitionFactory()

    assert StageTransition.objects.get(pk=transition.pk).is_correction is False


def test_public_id_is_unique():
    LeadFactory(public_id="PG-AAAAAA")

    assert_rejected(lambda: LeadFactory(public_id="PG-AAAAAA"))


@pytest.mark.parametrize("with_program", [True, False])
def test_second_open_lead_is_rejected(with_program):
    program = ProgramFactory() if with_program else None
    first = LeadFactory(program=program)

    assert_rejected(
        lambda: LeadFactory(
            prospect=first.prospect, program=program, cycle=first.cycle, stage="follow_up"
        )
    )


@pytest.mark.parametrize("with_program", [True, False])
@pytest.mark.parametrize(("stage", "reason"), [("admitted", None), ("lost", "cost")])
def test_closed_lead_allows_a_new_one(with_program, stage, reason):
    program = ProgramFactory() if with_program else None
    first = LeadFactory(program=program, stage=stage, loss_reason=reason)

    assert LeadFactory(prospect=first.prospect, program=program, cycle=first.cycle).pk


def test_another_program_allows_another_open_lead():
    first = LeadFactory(program=ProgramFactory())

    assert LeadFactory(prospect=first.prospect, program=None, cycle=first.cycle).pk


@pytest.mark.parametrize("factory", [StageTransitionFactory, FollowUpNoteFactory])
def test_history_cannot_be_updated(factory):
    row = factory()
    stored = type(row).objects.get(pk=row.pk)

    for instance in (row, stored):
        with pytest.raises(TypeError):
            instance.save()


@pytest.mark.parametrize(
    ("factory", "model"),
    [(StageTransitionFactory, StageTransition), (FollowUpNoteFactory, FollowUpNote)],
)
def test_history_cannot_be_deleted(factory, model):
    row = factory()

    with pytest.raises(TypeError):
        row.delete()

    assert model.objects.filter(pk=row.pk).exists()


def test_history_is_reachable_from_the_lead():
    lead = LeadFactory()
    transition = StageTransitionFactory(lead=lead)
    note = FollowUpNoteFactory(lead=lead)

    assert list(lead.transitions.all()) == [transition]
    assert list(lead.notes.all()) == [note]
