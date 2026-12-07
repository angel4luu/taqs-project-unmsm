from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.leads.domain import LossReason, Stage
from apps.leads.models import Lead
from apps.leads.tests.factories import LeadFactory
from apps.notifications.selectors import digest_leads
from apps.notifications.services import digest_sections

pytestmark = pytest.mark.django_db
LIMA = ZoneInfo("America/Lima")
NOW = datetime(2026, 12, 7, 9, tzinfo=LIMA)


def lead(*, age_hours=1, activity_days=0, follow_up=None, stage=Stage.NEW):
    row = LeadFactory(
        stage=stage,
        last_activity_at=NOW - timedelta(days=activity_days),
        follow_up_at=follow_up,
        loss_reason=LossReason.COST if stage == Stage.LOST else None,
    )
    Lead.objects.filter(pk=row.pk).update(created_at=NOW - timedelta(hours=age_hours))
    row.refresh_from_db()
    return row


def test_sections_are_prioritized_and_closed_leads_excluded():
    unattended = lead(age_hours=49, activity_days=4, follow_up=NOW - timedelta(days=1))
    follow_up = lead(age_hours=2, follow_up=NOW.replace(hour=18))
    stale = lead(age_hours=2, activity_days=4)
    lead(age_hours=47, activity_days=2)
    lead(age_hours=100, activity_days=5, stage=Stage.ADMITTED)
    lead(age_hours=100, activity_days=5, stage=Stage.LOST)
    sections = digest_sections(digest_leads(NOW), NOW)
    assert sections["unattended"] == [unattended]
    assert sections["follow_up"] == [follow_up]
    assert sections["inactive"] == [stale]


def test_threshold_setting_changes_selection(settings):
    row = lead(age_hours=30, activity_days=0)
    assert row not in list(digest_leads(NOW))
    settings.DIGEST_UNATTENDED_HOURS = 24
    assert row in list(digest_leads(NOW))


def test_selection_uses_lima_date_not_utc_date():
    late = datetime(2026, 12, 8, 1, tzinfo=ZoneInfo("UTC"))  # Monday 20:00 in Lima
    due_today = lead(age_hours=1, follow_up=datetime(2026, 12, 7, 23, tzinfo=LIMA))
    tomorrow = lead(age_hours=1, follow_up=datetime(2026, 12, 8, 1, tzinfo=LIMA))
    assert due_today in list(digest_leads(late))
    assert tomorrow not in list(digest_leads(late))


def test_selector_uses_constant_queries_for_fifty_leads(django_assert_num_queries):
    for _ in range(50):
        lead(age_hours=72)
    with django_assert_num_queries(1):
        rows = list(digest_leads(NOW))
        assert len(rows) == 50
        for row in rows:
            assert row.prospect.first_name
            assert row.program.name
