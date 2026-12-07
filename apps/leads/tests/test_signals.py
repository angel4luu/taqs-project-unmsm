from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.leads.domain import ConsentSource
from apps.leads.services import register_lead
from apps.leads.signals import lead_registered

pytestmark = pytest.mark.django_db


def _data():
    return {
        "first_name": "María",
        "last_name": "Prueba",
        "email": "maria@example.test",
        "phone": "987654321",
        "program": "mia",
        "channel": "web",
        "preferred_contact": "email",
        "consent": True,
    }


def test_registration_signal_and_request_time(current_cycle):
    events = []

    def capture(sender, **kwargs):
        events.append(
            (
                kwargs["lead"].pk,
                kwargs["created"],
                kwargs["source"],
                transaction.get_connection().in_atomic_block,
            )
        )

    lead_registered.connect(capture, weak=False)
    try:
        first = register_lead(_data(), source=ConsentSource.WEB_FORM).lead
        assert first.confirmation_requested_at is not None
        assert events == [(first.pk, True, ConsentSource.WEB_FORM, True)]

        old = timezone.now() - timedelta(days=3)
        type(first).objects.filter(pk=first.pk).update(confirmation_requested_at=old)
        reused = register_lead(_data(), source=ConsentSource.WEB_FORM).lead
        assert reused.pk == first.pk
        assert reused.confirmation_requested_at > old
        assert events[-1] == (first.pk, False, ConsentSource.WEB_FORM, True)

        type(first).objects.filter(pk=first.pk).update(confirmation_sent_at=timezone.now())
        sent_time = reused.confirmation_requested_at
        register_lead(_data(), source=ConsentSource.WEB_FORM)
        first.refresh_from_db()
        assert first.confirmation_requested_at == sent_time
    finally:
        lead_registered.disconnect(capture)


def test_staff_registration_does_not_set_request_time(current_cycle):
    user = UserFactory(personal=True)
    data = _data()
    data["email"] = "staff@example.test"
    data["phone"] = "987654322"
    lead = register_lead(data, source=ConsentSource.STAFF, actor=user).lead
    assert lead.confirmation_requested_at is None


def test_invalid_registration_emits_no_signal(current_cycle):
    events = []

    def capture(sender, **kwargs):
        events.append(kwargs)

    lead_registered.connect(capture, weak=False)
    try:
        data = _data()
        data["consent"] = False
        with pytest.raises(ValidationError):
            register_lead(data, source=ConsentSource.WEB_FORM)
        assert events == []
    finally:
        lead_registered.disconnect(capture)
