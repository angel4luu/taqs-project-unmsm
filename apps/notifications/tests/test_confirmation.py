import smtplib
import threading
from datetime import timedelta

import pytest
from django.core import mail
from django.db import close_old_connections, transaction
from django.utils import timezone

from apps.leads.domain import ConsentSource, CreatedVia
from apps.leads.tests.factories import LeadFactory, ProspectFactory
from apps.notifications.email import Outcome
from apps.notifications.services import send_confirmation

pytestmark = pytest.mark.django_db


def make_lead(**kwargs):
    prospect = ProspectFactory(email_normalized="ana@correo.pe")
    return LeadFactory(
        prospect=prospect, confirmation_requested_at=timezone.now() - timedelta(minutes=3), **kwargs
    )


def test_confirmation_sent_once_and_stamped():
    lead = make_lead()
    now = timezone.now()
    assert send_confirmation(lead.pk, ConsentSource.WEB_FORM, now) == Outcome.SENT
    lead.refresh_from_db()
    assert lead.confirmation_sent_at == now
    assert mail.outbox[0].to == ["ana@correo.pe"]
    assert send_confirmation(lead.pk, ConsentSource.WEB_FORM, now) == Outcome.SKIPPED
    assert len(mail.outbox) == 1


@pytest.mark.parametrize("source", [ConsentSource.STAFF, ConsentSource.IMPORT])
def test_other_sources_send_nothing(source):
    lead = make_lead()
    assert send_confirmation(lead.pk, source, timezone.now()) == Outcome.SKIPPED
    assert not mail.outbox


@pytest.mark.parametrize("created_via", [CreatedVia.SYNTHETIC, CreatedVia.IMPORT])
def test_synthetic_and_imported_leads_send_nothing(created_via):
    lead = make_lead(created_via=created_via)
    assert send_confirmation(lead.pk, ConsentSource.WEB_FORM, timezone.now()) == Outcome.SKIPPED
    assert not mail.outbox


def test_captured_confirmation_is_handled(settings):
    settings.EMAIL_ALLOWED_RECIPIENTS = ["team@upg.pe"]
    lead = make_lead()
    now = timezone.now()
    assert send_confirmation(lead.pk, ConsentSource.WEB_FORM, now) == Outcome.CAPTURED
    lead.refresh_from_db()
    assert lead.confirmation_sent_at == now
    assert not mail.outbox


def test_transport_failure_keeps_confirmation_pending(monkeypatch, caplog):
    lead = make_lead()

    def fail(*args, **kwargs):
        raise smtplib.SMTPException("ana@correo.pe")

    monkeypatch.setattr("django.core.mail.backends.locmem.EmailBackend.send_messages", fail)
    assert send_confirmation(lead.pk, ConsentSource.WEB_FORM, timezone.now()) is None
    lead.refresh_from_db()
    assert lead.confirmation_sent_at is None
    assert "confirmation failed" in caplog.text
    assert "ana@correo.pe" not in caplog.text


def test_placeholder_address_is_not_sent():
    lead = make_lead()
    lead.prospect.email_normalized = "ana@example.invalid"
    lead.prospect.save(update_fields=["email_normalized", "updated_at"])
    assert (
        send_confirmation(lead.pk, ConsentSource.WEB_FORM, timezone.now()) == Outcome.UNDELIVERABLE
    )
    assert not mail.outbox


@pytest.mark.django_db(transaction=True)
def test_locked_lead_is_skipped_without_waiting():
    lead = make_lead()
    locked = threading.Event()
    release = threading.Event()

    def hold_lock():
        close_old_connections()
        try:
            with transaction.atomic():
                type(lead).objects.select_for_update().get(pk=lead.pk)
                locked.set()
                release.wait(timeout=5)
        finally:
            close_old_connections()

    thread = threading.Thread(target=hold_lock)
    thread.start()
    try:
        assert locked.wait(timeout=5)
        assert send_confirmation(lead.pk, ConsentSource.WEB_FORM, timezone.now()) == Outcome.SKIPPED
        assert not mail.outbox
    finally:
        release.set()
        thread.join(timeout=5)
