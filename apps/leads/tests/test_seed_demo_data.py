"""`seed_demo_data`: demo users and about 60 leads (R17)."""

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.models import User
from apps.accounts.services import role_for
from apps.leads.domain import CreatedVia, Stage
from apps.leads.models import Lead, Prospect, StageTransition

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


def test_running_twice_does_not_duplicate_anything(demo):
    call_command("seed_demo_data")
    counts = (User.objects.count(), Prospect.objects.count(), Lead.objects.count(),
              StageTransition.objects.count())  # fmt: skip

    call_command("seed_demo_data")

    assert (User.objects.count(), Prospect.objects.count(), Lead.objects.count(),
            StageTransition.objects.count()) == counts  # fmt: skip
