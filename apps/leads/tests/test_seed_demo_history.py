"""`seed_demo_history`: three synthetic past cycles (feature 002, FR-013, research R7, T039)."""

import io
import logging
import statistics

import pytest
from django.core.management import CommandError, call_command

from apps.catalog.models import AdmissionCycle
from apps.leads.domain import CreatedVia, Stage
from apps.leads.models import Lead
from apps.leads.selectors import with_reached

pytestmark = pytest.mark.django_db

CODES = ["2025-II", "2026-I", "2026-II"]
TARGETS = {"2025-II": 0.241, "2026-I": 0.262, "2026-II": 0.268}
PER_CYCLE = 200


@pytest.fixture
def demo(settings):
    settings.DEMO_DATA_ALLOWED = True


def seed(*args):
    out = io.StringIO()
    call_command("seed_demo_history", "--per-cycle", str(PER_CYCLE), *args, stdout=out)
    return out.getvalue()


def test_refuses_when_demo_data_is_not_allowed(settings):
    settings.DEMO_DATA_ALLOWED = False

    with pytest.raises(CommandError, match="DEMO_DATA_ALLOWED"):
        call_command("seed_demo_history")

    assert not Lead.objects.filter(created_via=CreatedVia.SYNTHETIC).exists()


@pytest.mark.usefixtures("demo")
def test_creates_three_past_cycles_with_calibrated_figures(current_cycle):
    seed()

    for code in CODES:
        cycle = AdmissionCycle.objects.get(code=code)
        assert not cycle.is_current
        assert cycle.registration_closes < current_cycle.registration_opens
        leads = with_reached(Lead.objects.filter(cycle=cycle))
        assert leads.count() == PER_CYCLE
        applied = leads.filter(applied=True).count()
        assert applied == round(TARGETS[code] * PER_CYCLE)
        admitted = leads.filter(admitted=True).count()
        assert 0.5 <= admitted / applied <= 0.7
        hours = [
            (lead.first_contacted_at - lead.created_at).total_seconds() / 3600
            for lead in leads.exclude(first_contacted_at=None)
        ]
        assert 24 <= statistics.median(hours) <= 40
        assert set(leads.values_list("stage", flat=True)) <= {Stage.ADMITTED, Stage.LOST}
        assert set(leads.values_list("created_via", flat=True)) == {CreatedVia.SYNTHETIC}
        emails = leads.values_list("prospect__email_normalized", flat=True)
        assert all(email.endswith("@example.invalid") for email in emails)
    assert current_cycle.leads.count() == 0  # the current cycle is untouched


@pytest.mark.usefixtures("demo")
def test_leads_are_created_within_their_registration_calendar():
    seed()

    for code in CODES:
        cycle = AdmissionCycle.objects.get(code=code)
        dates = Lead.objects.filter(cycle=cycle).values_list("created_at", flat=True)
        assert all(cycle.registration_opens <= d.date() <= cycle.registration_closes for d in dates)


@pytest.mark.usefixtures("demo")
def test_second_run_skips_every_cycle():
    seed()

    output = seed()

    assert Lead.objects.count() == 3 * PER_CYCLE
    assert output.count("ya tiene interesados") == 3


@pytest.mark.usefixtures("demo")
def test_dry_run_writes_nothing():
    output = seed("--dry-run")

    assert Lead.objects.count() == 0
    assert not AdmissionCycle.objects.filter(code__in=CODES).exists()
    assert "2025-II" in output


@pytest.mark.usefixtures("demo")
def test_records_are_generated_deterministically():
    from apps.leads.management.commands.seed_demo_history import generate_records

    cycle = AdmissionCycle(code="2025-II")
    one = generate_records(cycle, "2025-II", PER_CYCLE, seed=7)
    two = generate_records(cycle, "2025-II", PER_CYCLE, seed=7)
    other = generate_records(cycle, "2025-II", PER_CYCLE, seed=8)

    def key(records):
        return [(r.channel, r.created_at, [t.to_stage for t in r.transitions]) for r in records]

    assert key(one) == key(two)
    assert key(one) != key(other)


@pytest.mark.usefixtures("demo")
def test_no_personal_data_in_output_or_logs(caplog):
    with caplog.at_level(logging.DEBUG):
        output = seed()

    text = output + caplog.text
    assert "@example.invalid" not in text
    assert "Sintético" not in text
