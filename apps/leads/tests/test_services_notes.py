"""`add_note` and `set_follow_up`: the follow-up log and the next follow-up date (R10)."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.http import Http404
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.leads.domain import LossReason, NoteKind, Stage
from apps.leads.models import Lead
from apps.leads.services import add_note, change_stage, register_lead, set_follow_up
from apps.leads.tests.factories import FollowUpNoteFactory, LeadFactory, StageTransitionFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor():
    return UserFactory(personal=True, display_name="Mesa de admisión")


def make_lead(stage=Stage.NEW, **fields):
    loss = {"loss_reason": LossReason.COST} if stage == Stage.LOST else {}
    lead = LeadFactory(stage=stage, **loss, **fields)
    StageTransitionFactory(lead=lead, to_stage=stage)
    return lead


def snapshot(lead):
    lead = Lead.objects.get(pk=lead.pk)
    return {
        field.attname: getattr(lead, field.attname)
        for field in Lead._meta.concrete_fields
        if field.attname not in {"follow_up_at", "updated_at"}
    }


# add_note


def test_a_note_is_appended_with_its_author_and_trimmed_body(actor):
    lead = make_lead()

    result = add_note(lead.public_id, NoteKind.CALL, "  Se envió el brochure.  ", actor=actor)

    assert result.public_id == lead.public_id
    note = lead.notes.get()
    assert note.kind == NoteKind.CALL
    assert note.body == "Se envió el brochure."
    assert note.author == actor
    assert note.author_label == "Mesa de admisión"
    assert note.is_system is False


def test_a_note_updates_last_activity(actor):
    lead = make_lead(last_activity_at=timezone.now() - timedelta(days=4))
    before = lead.last_activity_at

    add_note(lead.public_id, NoteKind.NOTE, "Revisar requisitos.", actor=actor)

    lead.refresh_from_db()
    assert lead.last_activity_at > before


@pytest.mark.parametrize("kind", [NoteKind.WHATSAPP, NoteKind.CALL, NoteKind.EMAIL])
def test_the_first_contact_note_sets_first_contacted_at(actor, kind):
    lead = make_lead()

    result = add_note(lead.public_id, kind, "Se le escribió.", actor=actor)

    assert result.first_contacted_at is not None
    lead.refresh_from_db()
    assert lead.first_contacted_at == lead.notes.get().created_at


def test_a_contact_note_does_not_move_the_stage(actor):
    lead = make_lead()

    add_note(lead.public_id, NoteKind.WHATSAPP, "Se le escribió.", actor=actor)

    lead.refresh_from_db()
    assert lead.stage == Stage.NEW
    assert lead.transitions.count() == 1


def test_an_internal_note_does_not_count_as_a_contact(actor):
    lead = make_lead()

    add_note(lead.public_id, NoteKind.NOTE, "Pendiente de llamar.", actor=actor)

    lead.refresh_from_db()
    assert lead.first_contacted_at is None


def test_a_system_note_does_not_count_as_a_contact(current_cycle):
    data = {
        "first_name": "Ana", "last_name": "Prueba", "email": "ana@example.test",
        "phone": "987654321", "program": "orientacion", "consent": True,
    }  # fmt: skip
    register_lead(data, source="web_form")

    lead = register_lead(data, source="web_form").lead

    lead.refresh_from_db()
    assert lead.notes.get().is_system
    assert lead.first_contacted_at is None


def test_a_later_contact_note_never_moves_first_contacted_at(actor):
    earlier = timezone.now() - timedelta(days=3)
    lead = make_lead(first_contacted_at=earlier)

    add_note(lead.public_id, NoteKind.CALL, "Segunda llamada.", actor=actor)

    lead.refresh_from_db()
    assert lead.first_contacted_at == earlier


def test_a_contact_note_after_a_stage_change_keeps_the_stage_change_time(actor):
    lead = make_lead()
    change_stage(lead.public_id, Stage.CONTACTED, actor=actor)
    lead.refresh_from_db()
    first = lead.first_contacted_at

    add_note(lead.public_id, NoteKind.EMAIL, "Se envió el correo.", actor=actor)

    lead.refresh_from_db()
    assert lead.first_contacted_at == first


@pytest.mark.parametrize("body", ["", "   ", "\n\t "])
def test_an_empty_body_is_rejected_and_nothing_changes(actor, body):
    lead = make_lead()
    before = lead.last_activity_at

    with pytest.raises(ValidationError) as error:
        add_note(lead.public_id, NoteKind.CALL, body, actor=actor)

    assert "body" in error.value.message_dict
    lead.refresh_from_db()
    assert lead.notes.count() == 0
    assert lead.last_activity_at == before
    assert lead.first_contacted_at is None


def test_a_body_over_two_thousand_characters_is_rejected(actor):
    lead = make_lead()

    with pytest.raises(ValidationError) as error:
        add_note(lead.public_id, NoteKind.NOTE, "x" * 2001, actor=actor)

    assert "body" in error.value.message_dict
    assert lead.notes.count() == 0


def test_two_thousand_characters_after_trimming_are_accepted(actor):
    lead = make_lead()

    add_note(lead.public_id, NoteKind.NOTE, "  " + "x" * 2000 + "  ", actor=actor)

    assert len(lead.notes.get().body) == 2000


def test_an_unknown_kind_is_rejected(actor):
    lead = make_lead()

    with pytest.raises(ValidationError) as error:
        add_note(lead.public_id, "sms", "Hola.", actor=actor)

    assert "kind" in error.value.message_dict
    assert lead.notes.count() == 0


def test_a_note_on_an_unknown_lead_is_not_found(actor):
    with pytest.raises(Http404):
        add_note("PG-222222", NoteKind.CALL, "Hola.", actor=actor)


def test_notes_are_appended_never_replaced(actor):
    lead = make_lead()
    FollowUpNoteFactory(lead=lead, body="anterior")

    add_note(lead.public_id, NoteKind.CALL, "nueva", actor=actor)

    assert sorted(lead.notes.values_list("body", flat=True)) == ["anterior", "nueva"]


# set_follow_up


def test_set_follow_up_sets_changes_and_clears_the_date(actor):
    lead = make_lead()
    first = timezone.now() + timedelta(days=2)
    second = timezone.now() + timedelta(days=9)

    assert set_follow_up(lead.public_id, first, actor=actor).follow_up_at == first
    assert set_follow_up(lead.public_id, second, actor=actor).follow_up_at == second
    assert set_follow_up(lead.public_id, None, actor=actor).follow_up_at is None
    lead.refresh_from_db()
    assert lead.follow_up_at is None


def test_set_follow_up_touches_nothing_else(actor):
    lead = make_lead(last_activity_at=timezone.now() - timedelta(days=4))
    before = snapshot(lead)

    set_follow_up(lead.public_id, timezone.now() + timedelta(days=1), actor=actor)

    assert snapshot(lead) == before
    assert lead.notes.count() == 0
    assert lead.transitions.count() == 1


def test_a_past_date_is_kept_so_the_lead_shows_as_overdue(actor):
    lead = make_lead()
    past = timezone.now() - timedelta(days=1)

    set_follow_up(lead.public_id, past, actor=actor)

    lead.refresh_from_db()
    assert lead.follow_up_at == past


def test_set_follow_up_on_an_unknown_lead_is_not_found(actor):
    with pytest.raises(Http404):
        set_follow_up("PG-222222", None, actor=actor)


@pytest.mark.parametrize(
    ("start", "target", "reason"),
    [(Stage.INTERVIEW, Stage.ADMITTED, None), (Stage.CONTACTED, Stage.LOST, LossReason.COST)],
)
def test_reaching_a_closed_stage_clears_the_follow_up(actor, start, target, reason):
    lead = make_lead(start)
    set_follow_up(lead.public_id, timezone.now() + timedelta(days=5), actor=actor)

    change_stage(lead.public_id, target, actor=actor, loss_reason=reason)

    lead.refresh_from_db()
    assert lead.follow_up_at is None
