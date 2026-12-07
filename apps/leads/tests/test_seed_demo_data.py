"""`seed_demo_data`: demo users and about 60 leads (R17)."""

from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import role_for
from apps.leads.domain import CLOSED_STAGES, CreatedVia, NoteKind, Stage
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition

pytestmark = pytest.mark.django_db

PASSWORD = "clave-demo-segura-1"


@pytest.fixture
def demo(settings):
    settings.DEMO_DATA_ALLOWED = True
    settings.DEMO_USER_PASSWORD = PASSWORD


def test_refuses_when_demo_data_is_not_allowed(settings):
    settings.DEMO_DATA_ALLOWED = False
    settings.DEMO_USER_PASSWORD = PASSWORD

    with pytest.raises(CommandError, match="DEMO_DATA_ALLOWED"):
        call_command("seed_demo_data")

    assert not User.objects.filter(email__endswith="@posgrado.demo").exists()
    assert Lead.objects.count() == 0


def test_refuses_without_a_password(settings):
    settings.DEMO_DATA_ALLOWED = True
    settings.DEMO_USER_PASSWORD = ""

    with pytest.raises(CommandError, match="DEMO_USER_PASSWORD"):
        call_command("seed_demo_data")


def test_creates_the_demo_users(demo):
    call_command("seed_demo_data")

    director = User.objects.get(email="director@posgrado.demo")
    personal = User.objects.get(email="personal@posgrado.demo")
    assert director.check_password(PASSWORD)
    assert personal.check_password(PASSWORD)
    assert (role_for(director), director.is_staff) == ("director", True)
    assert (role_for(personal), personal.is_staff) == ("personal", False)


def test_creates_about_sixty_leads_across_all_stages(demo):
    call_command("seed_demo_data")

    assert 55 <= Lead.objects.count() <= 70
    assert set(Lead.objects.values_list("stage", flat=True)) == set(Stage)


def test_history_satisfies_the_stage_invariant(demo):
    call_command("seed_demo_data")

    for lead in Lead.objects.all():
        steps = list(lead.transitions.order_by("created_at", "id"))
        assert steps[0].from_stage is None
        assert steps[0].to_stage == Stage.NEW
        assert lead.stage == steps[-1].to_stage
        for before, after in zip(steps, steps[1:], strict=False):
            assert after.from_stage == before.to_stage
        assert (lead.loss_reason is not None) == (lead.stage == Stage.LOST)


def test_channels_and_sources(demo):
    call_command("seed_demo_data")

    whatsapp = Lead.objects.filter(channel="whatsapp")
    others = Lead.objects.exclude(channel="whatsapp")
    assert whatsapp.exists()
    assert set(whatsapp.values_list("created_via", flat=True)) == {CreatedVia.STAFF}
    assert set(others.values_list("created_via", flat=True)) == {CreatedVia.WEB_FORM}
    assert not Lead.objects.filter(created_via=CreatedVia.IMPORT).exists()
    labels = set(
        StageTransition.objects.filter(from_stage__isnull=True).values_list(
            "actor_label", flat=True
        )
    )
    assert labels <= {
        "Formulario web",
        User.objects.get(email="personal@posgrado.demo").display_name,
    }


def test_notes_of_every_kind_by_the_demo_staff(demo):
    call_command("seed_demo_data")

    staff_notes = FollowUpNote.objects.filter(is_system=False)
    assert set(staff_notes.values_list("kind", flat=True)) == set(NoteKind)
    personal = User.objects.get(email="personal@posgrado.demo")
    assert set(staff_notes.values_list("author", flat=True)) == {personal.pk}


def test_every_lead_out_of_new_was_contacted(demo):
    call_command("seed_demo_data")

    for lead in Lead.objects.exclude(stage=Stage.NEW):
        assert lead.first_contacted_at is not None
    # Some new leads were already written to, others not yet: both show in the portal.
    new = Lead.objects.filter(stage=Stage.NEW)
    assert new.filter(first_contacted_at__isnull=True).exists()
    assert new.filter(first_contacted_at__isnull=False).exists()


def test_follow_up_dates_only_on_open_leads_and_some_are_overdue(demo):
    call_command("seed_demo_data")

    scheduled = Lead.objects.filter(follow_up_at__isnull=False)
    assert not scheduled.filter(stage__in=CLOSED_STAGES).exists()
    now = timezone.now()
    assert scheduled.filter(follow_up_at__lt=now).exists()
    assert scheduled.filter(follow_up_at__gt=now).exists()


def test_running_twice_does_not_duplicate_anything(demo):
    call_command("seed_demo_data")
    counts = (User.objects.count(), Prospect.objects.count(), Lead.objects.count(),
              StageTransition.objects.count(), FollowUpNote.objects.count())  # fmt: skip

    call_command("seed_demo_data")

    assert (User.objects.count(), Prospect.objects.count(), Lead.objects.count(),
            StageTransition.objects.count(), FollowUpNote.objects.count()) == counts  # fmt: skip


def test_demo_dates_feed_digest_without_sending_email(demo, django_capture_on_commit_callbacks):
    from statistics import median

    with django_capture_on_commit_callbacks(execute=True):
        call_command("seed_demo_data")
    now = timezone.now()
    assert Lead.objects.filter(stage=Stage.NEW, created_at__lt=now - timedelta(hours=48)).exists()
    assert (
        Lead.objects.exclude(stage__in=CLOSED_STAGES)
        .filter(last_activity_at__lt=now - timedelta(days=3))
        .exists()
    )
    response_hours = [
        (lead.first_contacted_at - lead.created_at).total_seconds() / 3600
        for lead in Lead.objects.filter(first_contacted_at__isnull=False)
    ]
    assert 6 <= median(response_hours) <= 72
    assert not mail.outbox


def test_no_follow_up_date_before_the_lead_was_created(demo):
    call_command("seed_demo_data")

    for lead in Lead.objects.filter(follow_up_at__isnull=False):
        assert lead.follow_up_at > lead.created_at, lead.public_id
