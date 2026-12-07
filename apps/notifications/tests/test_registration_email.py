import pytest
from django.core import mail
from django.db import transaction

from apps.accounts.tests.factories import UserFactory
from apps.leads.domain import ConsentSource
from apps.leads.services import register_lead
from apps.leads.tests.test_signals import _data

pytestmark = pytest.mark.django_db


def test_web_registration_sends_after_commit(django_capture_on_commit_callbacks, current_cycle):
    data = _data()
    data["email"] = "ana@correo.pe"
    with django_capture_on_commit_callbacks(execute=True):
        lead = register_lead(data, source=ConsentSource.WEB_FORM).lead
        assert not mail.outbox
    lead.refresh_from_db()
    assert len(mail.outbox) == 1
    assert lead.confirmation_sent_at is not None
    with django_capture_on_commit_callbacks(execute=True):
        register_lead(data, source=ConsentSource.WEB_FORM)
    assert len(mail.outbox) == 1


def test_unexpected_callback_error_does_not_break_registration(
    monkeypatch, django_capture_on_commit_callbacks, caplog, current_cycle
):
    def fail(*args, **kwargs):
        raise ValueError("private@correo.pe")

    monkeypatch.setattr("apps.notifications.receivers.send_confirmation", fail)
    data = _data()
    data["email"] = "ana@correo.pe"
    with django_capture_on_commit_callbacks(execute=True):
        lead = register_lead(data, source=ConsentSource.WEB_FORM).lead
    assert lead.pk
    assert "private@correo.pe" not in caplog.text
    assert "confirmation failed" in caplog.text


def test_rolled_back_registration_sends_nothing(django_capture_on_commit_callbacks, current_cycle):
    data = _data()
    data["email"] = "rollback@correo.pe"
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(RuntimeError), transaction.atomic():
            register_lead(data, source=ConsentSource.WEB_FORM)
            raise RuntimeError("rollback")
    assert not mail.outbox


def test_staff_created_lead_gets_confirmation_after_web_reregistration(
    django_capture_on_commit_callbacks, current_cycle
):
    data = _data()
    data["email"] = "later@correo.pe"
    staff = UserFactory(personal=True)
    lead = register_lead(data, source=ConsentSource.STAFF, actor=staff).lead
    assert lead.confirmation_requested_at is None
    with django_capture_on_commit_callbacks(execute=True):
        reused = register_lead(data, source=ConsentSource.WEB_FORM).lead
    assert reused.pk == lead.pk
    assert len(mail.outbox) == 1
