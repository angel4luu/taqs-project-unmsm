"""Database queries for pending confirmations and daily digests."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import DIRECTOR_GROUP, PERSONAL_GROUP
from apps.leads.domain import CLOSED_STAGES, CreatedVia, Stage
from apps.leads.models import Lead
from apps.notifications.email import is_deliverable


def confirmation_candidates(now):
    return (
        Lead.objects.filter(
            confirmation_sent_at__isnull=True,
            confirmation_requested_at__gte=now - timedelta(hours=24),
            confirmation_requested_at__lte=now - timedelta(minutes=2),
        )
        .exclude(created_via__in=[CreatedVia.SYNTHETIC, CreatedVia.IMPORT])
        .select_related("prospect", "program")
        .order_by("confirmation_requested_at", "pk")
    )


def digest_leads(now):
    local_now = timezone.localtime(now, ZoneInfo("America/Lima"))
    tomorrow = local_now.date() + timedelta(days=1)
    tomorrow_start = timezone.make_aware(
        local_now.replace(
            year=tomorrow.year,
            month=tomorrow.month,
            day=tomorrow.day,
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        ).replace(tzinfo=None),
        local_now.tzinfo,
    )
    criteria = (
        Q(stage=Stage.NEW, created_at__lt=now - timedelta(hours=settings.DIGEST_UNATTENDED_HOURS))
        | Q(follow_up_at__lt=tomorrow_start)
        | Q(last_activity_at__lt=now - timedelta(days=settings.DIGEST_INACTIVE_DAYS))
    )
    return (
        Lead.objects.exclude(stage__in=CLOSED_STAGES)
        .filter(criteria)
        .select_related("prospect", "program", "assigned_to")
        .order_by("created_at", "pk")
    )


def digest_recipients(leads):
    # A staff address that can never be delivered gets no digest instead of failing every run.
    staff = [
        user
        for user in User.objects.filter(is_active=True, groups__name=PERSONAL_GROUP)
        .exclude(email="")
        .exclude(groups__name=DIRECTOR_GROUP)
        .distinct()
        if is_deliverable(user.email)
    ]
    by_id = {user.pk: user for user in staff}
    result = {}
    for lead in leads:
        recipients = [by_id[lead.assigned_to_id]] if lead.assigned_to_id in by_id else staff
        for user in recipients:
            result.setdefault(user, []).append(lead)
    return result
