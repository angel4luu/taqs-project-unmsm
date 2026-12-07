"""Per-cycle history rows (feature 002, data-model §3.4, FR-014, T029)."""

import datetime as dt

import pytest

from apps.catalog.models import AdmissionCycle
from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.leads.domain import Stage
from apps.reporting.selectors import cycle_history
from apps.reporting.tests.factories import correct_last_move, lead_in

pytestmark = pytest.mark.django_db


@pytest.fixture
def past():
    return AdmissionCycleFactory(
        code="2026-II",
        registration_opens=dt.date(2026, 5, 1),
        registration_closes=dt.date(2026, 8, 31),
    )


@pytest.fixture
def older():
    return AdmissionCycleFactory(
        code="2026-I",
        registration_opens=dt.date(2025, 11, 1),
        registration_closes=dt.date(2026, 2, 28),
    )


def row(code):
    return next(r for r in cycle_history() if r["proceso"] == code)


def test_one_row_per_cycle_with_leads_oldest_first(past, older, current_cycle):
    lead_in(past)
    lead_in(older)
    lead_in(current_cycle)
    AdmissionCycleFactory(code="2025-II")  # no leads: no row

    codes = [r["proceso"] for r in cycle_history()]

    assert codes == ["2026-I", "2026-II", current_cycle.code]


def test_counts_conversion_and_flags(past):
    lead_in(past, Stage.NEW)
    lead_in(past, Stage.CONTACTED)
    lead_in(past, Stage.ENROLLED)
    lead_in(past, Stage.ADMITTED)
    applied_then_lost = lead_in(past, Stage.ENROLLED)
    applied_then_lost.transitions.create(
        from_stage=Stage.ENROLLED, to_stage=Stage.LOST, loss_reason="cost", actor_label="Prueba"
    )
    corrected = lead_in(past, Stage.ENROLLED)
    correct_last_move(corrected, Stage.CONTACTED)

    result = row("2026-II")

    assert result["interesados"] == 6
    assert result["postulantes"] == 3  # enrolled, admitted, applied-then-lost
    assert result["admitidos"] == 1
    assert result["conversion"] == 50.0
    assert result["vigente"] is False
    assert result["sintetico"] is False


def test_conversion_rounds_half_up_to_one_decimal(past):
    for _ in range(7):
        lead_in(past, Stage.NEW)
    lead_in(past, Stage.ENROLLED)  # 1 / 8 = 12.5 %

    assert row("2026-II")["conversion"] == 12.5


def test_median_first_response_hours(past):
    for hours in (10, 20, 31.5, 40):
        lead_in(past, Stage.CONTACTED, first_contact_hours=hours)
    lead_in(past, Stage.NEW)  # never contacted: ignored

    assert row("2026-II")["mediana_horas_primera_respuesta"] == 25.8  # (20 + 31.5) / 2 = 25.75


def test_median_is_null_without_contacts(past):
    lead_in(past, Stage.NEW)

    assert row("2026-II")["mediana_horas_primera_respuesta"] is None


def test_current_cycle_is_vigente(current_cycle):
    lead_in(current_cycle)

    assert row(current_cycle.code)["vigente"] is True


def test_sintetico_only_when_every_lead_is_synthetic(past, older):
    lead_in(past, synthetic=True)
    lead_in(past, synthetic=True)
    lead_in(older, synthetic=True)
    lead_in(older, synthetic=False)

    assert row("2026-II")["sintetico"] is True
    assert row("2026-I")["sintetico"] is False


def test_no_cycles_with_leads():
    AdmissionCycle.objects.update(is_current=False)

    assert cycle_history() == []
