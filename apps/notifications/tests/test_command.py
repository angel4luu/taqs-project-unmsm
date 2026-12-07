from datetime import datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core import mail
from django.core.management import CommandError, call_command

from apps.accounts.tests.factories import UserFactory
from apps.leads.models import Lead
from apps.leads.tests.factories import LeadFactory, ProspectFactory

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 7, 9, tzinfo=ZoneInfo("America/Lima"))


def setup_jobs():
    UserFactory(personal=True, email="personal@posgrado.demo")
    stale = LeadFactory()
    Lead.objects.filter(pk=stale.pk).update(created_at=NOW - timedelta(days=4))
    LeadFactory(
        prospect=ProspectFactory(email_normalized="ana@correo.pe"),
        confirmation_requested_at=NOW - timedelta(minutes=3),
    )


def test_command_runs_both_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.timezone.now", lambda: NOW
    )
    setup_jobs()
    out = StringIO()
    call_command("run_scheduled_jobs", stdout=out)
    assert "Confirmaciones:" in out.getvalue()
    assert "Resumen diario:" in out.getvalue()
    assert len(mail.outbox) == 2
    out = StringIO()
    call_command("run_scheduled_jobs", stdout=out)
    assert "ya enviado hoy" in out.getvalue()
    assert len(mail.outbox) == 2


def test_dry_run_changes_nothing(monkeypatch):
    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.timezone.now", lambda: NOW
    )
    setup_jobs()
    out = StringIO()
    call_command("run_scheduled_jobs", dry_run=True, stdout=out)
    assert out.getvalue().count("(simulación)") == 2
    assert not mail.outbox


def test_one_part_failure_does_not_stop_the_other(monkeypatch):
    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.timezone.now", lambda: NOW
    )
    setup_jobs()

    def fail(*args, **kwargs):
        raise ValueError("private@correo.pe")

    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.send_digests", fail
    )
    with pytest.raises(CommandError):
        call_command("run_scheduled_jobs", stdout=StringIO())
    assert len(mail.outbox) == 1


def test_digest_now_forces_sunday(monkeypatch):
    sunday = NOW - timedelta(days=1)
    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.timezone.now", lambda: sunday
    )
    setup_jobs()
    out = StringIO()
    call_command("run_scheduled_jobs", digest_now=True, stdout=out)
    assert "Resumen diario: 1 destinatario" in out.getvalue()


def test_confirmation_part_failure_still_runs_digest(monkeypatch):
    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.timezone.now", lambda: NOW
    )
    setup_jobs()

    def fail(*args, **kwargs):
        raise ValueError("private@correo.pe")

    monkeypatch.setattr(
        "apps.notifications.management.commands.run_scheduled_jobs.retry_confirmations", fail
    )
    with pytest.raises(CommandError):
        call_command("run_scheduled_jobs", stdout=StringIO())
    assert len(mail.outbox) == 1
