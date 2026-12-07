from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.leads.domain import CreatedVia
from apps.leads.tests.factories import LeadFactory, ProspectFactory
from apps.notifications.email import Outcome
from apps.notifications.selectors import confirmation_candidates
from apps.notifications.services import retry_confirmations

pytestmark = pytest.mark.django_db


def test_retry_uses_latest_web_request_not_creation_time():
    now = timezone.now()
    fresh = LeadFactory(
        prospect=ProspectFactory(email_normalized="fresh@correo.pe"),
        created_via=CreatedVia.STAFF,
        confirmation_requested_at=now - timedelta(hours=23),
    )
    LeadFactory(confirmation_requested_at=now - timedelta(hours=25))
    LeadFactory(confirmation_requested_at=now - timedelta(minutes=1))
    LeadFactory(created_via=CreatedVia.STAFF, confirmation_requested_at=None)
    assert list(confirmation_candidates(now)) == [fresh]
    counts = retry_confirmations(now)
    assert (counts.pending, counts.sent) == (1, 1)
    assert len(mail.outbox) == 1
    assert retry_confirmations(now).pending == 0


def test_dry_run_does_not_send_or_stamp():
    now = timezone.now()
    lead = LeadFactory(
        prospect=ProspectFactory(email_normalized="dry@correo.pe"),
        confirmation_requested_at=now - timedelta(minutes=3),
    )
    assert retry_confirmations(now, dry_run=True).pending == 1
    lead.refresh_from_db()
    assert lead.confirmation_sent_at is None
    assert not mail.outbox


def test_retry_counts_sent_captured_invalid_and_failed(settings, monkeypatch):
    from apps.notifications import services

    now = timezone.now()
    for address in (
        "sent@correo.pe",
        "capture@other.pe",
        "bad@example.invalid",
        "fail@correo.pe",
    ):
        LeadFactory(
            prospect=ProspectFactory(email_normalized=address),
            confirmation_requested_at=now - timedelta(minutes=3),
        )
    settings.EMAIL_ALLOWED_RECIPIENTS = ["@correo.pe"]
    real_send = services.send_email

    def failing_send(template, to, context, *, ref):
        if to == "fail@correo.pe":
            raise OSError("private address")
        return real_send(template, to, context, ref=ref)

    monkeypatch.setattr(services, "send_email", failing_send)
    counts = retry_confirmations(now)
    assert (counts.pending, counts.sent, counts.captured, counts.undeliverable, counts.failed) == (
        4,
        1,
        1,
        1,
        1,
    )


def test_a_skipped_candidate_is_not_a_failure(monkeypatch):
    # Another sender holds the lead or handled it in the meantime: nothing failed.
    now = timezone.now()
    LeadFactory(
        prospect=ProspectFactory(email_normalized="race@correo.pe"),
        confirmation_requested_at=now - timedelta(minutes=3),
    )
    monkeypatch.setattr(
        "apps.notifications.services.send_confirmation", lambda *args: Outcome.SKIPPED
    )
    counts = retry_confirmations(now)
    assert (counts.pending, counts.skipped, counts.failed) == (1, 1, 0)
