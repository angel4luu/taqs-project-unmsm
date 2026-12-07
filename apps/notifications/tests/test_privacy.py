from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.leads.models import Lead
from apps.leads.tests.factories import LeadFactory, ProspectFactory

pytestmark = pytest.mark.django_db


def test_scheduled_output_and_logs_contain_no_personal_data(caplog):
    now = timezone.now()
    UserFactory(personal=True, email="private.staff@upg.pe")
    stale = LeadFactory(
        prospect=ProspectFactory(
            first_name="DistinctiveDigestName", email_normalized="digest@correo.pe"
        )
    )
    Lead.objects.filter(pk=stale.pk).update(created_at=now - timedelta(days=5))
    LeadFactory(
        prospect=ProspectFactory(
            first_name="DistinctivePrivateName", email_normalized="secret@correo.pe"
        ),
        confirmation_requested_at=now - timedelta(minutes=3),
    )
    out = StringIO()
    with caplog.at_level("DEBUG"):
        call_command("run_scheduled_jobs", digest_now=True, stdout=out)
    combined = caplog.text + out.getvalue()
    assert "DistinctivePrivateName" not in combined
    assert "DistinctiveDigestName" not in combined
    assert "secret@correo.pe" not in combined
    assert "private.staff@upg.pe" not in combined


def test_leads_app_does_not_import_notifications():
    from pathlib import Path

    source = Path(__file__).resolve().parents[2] / "leads"
    for path in source.rglob("*.py"):
        if "tests" not in path.parts:
            assert "apps.notifications" not in path.read_text()
