"""The current cycle's projection (feature 002, research R8, FR-015, T030)."""

import datetime as dt

import pytest

from apps.catalog.models import AdmissionCycle
from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.reporting.selectors import current_projection
from apps.reporting.tests.factories import lead_in

pytestmark = pytest.mark.django_db


@pytest.fixture
def current():
    """A 100-day registration calendar: 1 Nov 2026 → 9 Feb 2027."""
    AdmissionCycle.objects.update(is_current=False)
    return AdmissionCycleFactory(
        code="P-2027",
        registration_opens=dt.date(2026, 11, 1),
        registration_closes=dt.date(2027, 2, 9),
        is_current=True,
    )


def earlier(code, opens, days, lead_days):
    """An earlier cycle of `days` days with one lead created on each day in `lead_days`."""
    cycle = AdmissionCycleFactory(
        code=code, registration_opens=opens, registration_closes=opens + dt.timedelta(days=days)
    )
    for day in lead_days:
        created = dt.datetime.combine(opens, dt.time(12), tzinfo=dt.UTC) + dt.timedelta(days=day)
        lead_in(cycle, created=created)
    return cycle


def at(day):
    return dt.date(2026, 11, 1) + dt.timedelta(days=day)


def add_current_leads(current, n):
    for _ in range(n):
        lead_in(current)


def test_no_current_cycle_means_no_projection():
    AdmissionCycle.objects.update(is_current=False)

    assert current_projection(dt.date(2026, 12, 7)) is None


def test_without_earlier_cycles_expected_is_empty(current):
    add_current_leads(current, 3)

    result = current_projection(at(30))

    assert result == {
        "proceso": "P-2027",
        "avance_calendario": 30.0,
        "interesados_hoy": 3,
        "fraccion_historica_a_esta_fecha": 0,
        "interesados_esperados_al_cierre": None,
        "cierre_inscripciones": dt.date(2027, 2, 9),
    }


def test_fraction_is_the_average_share_of_earlier_cycles_at_the_same_point(current):
    # 30 % of the way through each earlier calendar:
    # A (50 days → day 15): leads on days 1, 5, 20, 40 → 2 of 4 = 0.5
    # B (200 days → day 60): leads on days 10, 100, 150, 190, 199 → 1 of 5 = 0.2
    earlier("2026-I", dt.date(2025, 11, 1), 50, [1, 5, 20, 40])
    earlier("2026-II", dt.date(2026, 3, 1), 200, [10, 100, 150, 190, 199])
    add_current_leads(current, 7)

    result = current_projection(at(30))

    assert result["fraccion_historica_a_esta_fecha"] == 0.35
    assert result["interesados_esperados_al_cierre"] == 20  # round(7 / 0.35)


def test_cycles_after_the_current_one_or_without_leads_are_ignored(current):
    earlier("2026-I", dt.date(2025, 11, 1), 50, [1, 5, 20, 40])
    earlier("2027-II", dt.date(2027, 5, 1), 50, [1])  # opens later
    earlier("2025-II", dt.date(2025, 5, 1), 50, [])  # no leads
    add_current_leads(current, 1)

    assert current_projection(at(30))["fraccion_historica_a_esta_fecha"] == 0.5


@pytest.mark.parametrize(("today", "progress"), [(at(-5), 0.0), (at(0), 0.0), (at(150), 100.0)])
def test_calendar_progress_is_clamped(current, today, progress):
    assert current_projection(today)["avance_calendario"] == progress


def test_zero_fraction_gives_no_expected_total(current):
    earlier("2026-I", dt.date(2025, 11, 1), 50, [40, 45])  # nothing by day 15
    add_current_leads(current, 2)

    result = current_projection(at(30))

    assert result["fraccion_historica_a_esta_fecha"] == 0
    assert result["interesados_esperados_al_cierre"] is None
