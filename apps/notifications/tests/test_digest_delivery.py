import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core import mail
from django.db import close_old_connections, transaction

from apps.accounts.tests.factories import UserFactory
from apps.leads.domain import Stage
from apps.leads.models import Lead
from apps.leads.tests.factories import LeadFactory
from apps.notifications.models import DigestDelivery
from apps.notifications.services import send_digests

pytestmark = pytest.mark.django_db
LIMA = ZoneInfo("America/Lima")
MONDAY = datetime(2026, 12, 7, 9, tzinfo=LIMA)


def prepare():
    user = UserFactory(personal=True, email="personal@posgrado.demo")
    row = LeadFactory(stage=Stage.NEW)
    Lead.objects.filter(pk=row.pk).update(created_at=MONDAY - timedelta(hours=84))
    return user, row


def test_digest_once_per_lima_day_and_next_day():
    user, _ = prepare()
    first = send_digests(MONDAY)
    assert (first.due, first.recipients, first.sent) == (True, 1, 1)
    assert len(mail.outbox) == 1
    second = send_digests(MONDAY + timedelta(minutes=15))
    assert second.already_sent == 1
    assert len(mail.outbox) == 1
    next_day = send_digests(MONDAY + timedelta(days=1))
    assert next_day.sent == 1
    assert DigestDelivery.objects.filter(recipient=user).count() == 2


def test_not_due_and_force():
    prepare()
    assert not send_digests(MONDAY.replace(hour=7, minute=59)).due
    sunday = MONDAY - timedelta(days=1)
    assert not send_digests(sunday).due
    assert send_digests(sunday, force=True).sent == 1


def test_dry_run_changes_nothing():
    prepare()
    result = send_digests(MONDAY, dry_run=True)
    assert result.recipients == 1
    assert not DigestDelivery.objects.exists()
    assert not mail.outbox


def test_allow_list_capture_marks_digest_handled(settings):
    user, _ = prepare()
    settings.EMAIL_ALLOWED_RECIPIENTS = ["team@upg.pe"]
    first = send_digests(MONDAY)
    assert first.captured == 1
    assert not mail.outbox
    assert DigestDelivery.objects.get(recipient=user).sent_at is not None
    assert send_digests(MONDAY).already_sent == 1


def test_failure_retries_only_pending_recipient(monkeypatch):
    user, _ = prepare()
    other = UserFactory(personal=True, email="other@posgrado.demo")
    from apps.notifications import services

    real_send = services.send_email

    def fail_one(template, to, context, *, ref):
        if to == user.email:
            raise OSError("private@correo.pe")
        return real_send(template, to, context, ref=ref)

    monkeypatch.setattr(services, "send_email", fail_one)
    first = send_digests(MONDAY)
    assert (first.failed, first.sent) == (1, 1)
    assert DigestDelivery.objects.get(recipient=user).sent_at is None
    assert DigestDelivery.objects.get(recipient=other).sent_at is not None
    monkeypatch.setattr(services, "send_email", real_send)
    second = send_digests(MONDAY)
    assert (second.sent, second.already_sent) == (1, 1)


@pytest.mark.django_db(transaction=True)
def test_locked_delivery_marker_is_skipped():
    user, _ = prepare()
    marker = DigestDelivery.objects.create(recipient=user, day=MONDAY.date())
    locked = threading.Event()
    release = threading.Event()

    def hold_lock():
        close_old_connections()
        try:
            with transaction.atomic():
                DigestDelivery.objects.select_for_update().get(pk=marker.pk)
                locked.set()
                release.wait(timeout=5)
        finally:
            close_old_connections()

    thread = threading.Thread(target=hold_lock)
    thread.start()
    try:
        assert locked.wait(timeout=5)
        assert send_digests(MONDAY).sent == 0
        assert not mail.outbox
    finally:
        release.set()
        thread.join(timeout=5)
    assert send_digests(MONDAY).sent == 1


def test_unreachable_staff_never_fails_the_run():
    prepare()
    UserFactory(personal=True, email="helper@example.com")
    first = send_digests(MONDAY)
    again = send_digests(MONDAY + timedelta(minutes=15))
    assert (first.recipients, first.sent, first.failed) == (1, 1, 0)
    assert (again.already_sent, again.failed) == (1, 0)


def test_follow_up_line_reads_as_a_scheduled_date():
    UserFactory(personal=True, email="personal@posgrado.demo")
    row = LeadFactory(stage=Stage.FOLLOW_UP)
    Lead.objects.filter(pk=row.pk).update(
        created_at=MONDAY - timedelta(days=10),
        last_activity_at=MONDAY - timedelta(hours=1),
        follow_up_at=MONDAY - timedelta(days=2),
    )
    send_digests(MONDAY)
    body = mail.outbox[0].body
    assert "En seguimiento · programado para el 05-dic (vencido hace 2 días)" in body
    assert "seguimiento: " not in body
