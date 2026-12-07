from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.leads.domain import ConsentSource, NoteKind, Stage
from apps.leads.models import FollowUpNote, Lead, StageTransition
from apps.leads.services import add_note, backdate_lead, change_stage, register_lead
from apps.leads.tests.test_signals import _data

pytestmark = pytest.mark.django_db


def test_backdate_keeps_history_order_and_first_response(settings, current_cycle):
    settings.DEMO_DATA_ALLOWED = True
    actor = UserFactory(personal=True)
    lead = register_lead(_data(), source=ConsentSource.WEB_FORM).lead
    add_note(lead.public_id, NoteKind.NOTE, "Pendiente", actor=actor)
    add_note(lead.public_id, NoteKind.CALL, "Respondió", actor=actor)
    change_stage(lead.public_id, Stage.CONTACTED, actor=actor)
    change_stage(lead.public_id, Stage.FOLLOW_UP, actor=actor)

    target = timezone.now() - timedelta(days=7)
    backdate_lead(lead.public_id, target, timedelta(hours=24))
    lead.refresh_from_db()
    assert lead.created_at == target
    assert lead.first_contacted_at == target + timedelta(hours=24)
    events = list(StageTransition.objects.filter(lead=lead).values_list("created_at", flat=True))
    events += list(FollowUpNote.objects.filter(lead=lead).values_list("created_at", flat=True))
    assert sorted(events) == sorted(set(events))
    assert min(events) == target
    assert max(events) == lead.last_activity_at
    assert max(events) < timezone.now()
    # The web request moves with the creation, so seeding leaves nothing to retry.
    assert lead.confirmation_requested_at == target


def test_backdate_refuses_when_not_demo(settings, current_cycle):
    settings.DEMO_DATA_ALLOWED = False
    lead = register_lead(_data(), source=ConsentSource.WEB_FORM).lead
    with pytest.raises(ValidationError):
        backdate_lead(lead.public_id, timezone.now() - timedelta(days=5), timedelta(hours=24))


def test_backdate_refuses_old_lead(settings, current_cycle):
    settings.DEMO_DATA_ALLOWED = True
    lead = register_lead(_data(), source=ConsentSource.WEB_FORM).lead
    Lead.objects.filter(pk=lead.pk).update(created_at=timezone.now() - timedelta(hours=2))
    with pytest.raises(ValidationError):
        backdate_lead(lead.public_id, timezone.now() - timedelta(days=5), timedelta(hours=24))
