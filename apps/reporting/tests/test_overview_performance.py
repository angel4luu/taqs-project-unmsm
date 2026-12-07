"""The overview stays within budget with four cycles of 1,000 leads (feature 002, SC-004, T037).

The query count is the CI gate; the timing is `slow` (fails locally, warns on CI runners).
"""

import datetime as dt
import time

import pytest
from django.utils import timezone

from apps.catalog.models import Program
from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.leads.domain import Channel, ConsentSource, CreatedVia, Stage
from apps.leads.models import Lead, Prospect, StageTransition
from apps.leads.tests.factories import _public_id
from tests.contract.test_performance import within_budget

pytestmark = pytest.mark.django_db

URL = "/api/v1/reports/overview/"
PER_CYCLE = 1_000
BUDGET_SECONDS = 1.0  # SC-004


@pytest.fixture
def four_cycles(current_cycle):
    now = timezone.now()
    program = Program.objects.first()
    cycles = [
        AdmissionCycleFactory(
            code=f"H-{year}",
            registration_opens=dt.date(year, 1, 1),
            registration_closes=dt.date(year, 4, 30),
        )
        for year in (2023, 2024, 2025)
    ] + [current_cycle]
    for c, cycle in enumerate(cycles):
        prospects = Prospect.objects.bulk_create(
            Prospect(
                first_name="Interesado",
                last_name=f"Demo {n}",
                email_normalized=f"overview{c}-{n}@example.test",
                consent_at=now,
                consent_text_version="v1-2026-11",
                consent_source=ConsentSource.WEB_FORM,
            )
            for n in range(PER_CYCLE)
        )
        leads = Lead.objects.bulk_create(
            Lead(
                public_id=_public_id(700_000 + c * PER_CYCLE + n),
                prospect=prospect,
                program=program,
                cycle=cycle,
                stage=Stage.ENROLLED if n % 4 == 0 else Stage.CONTACTED,
                channel=Channel.WEB,
                created_via=CreatedVia.WEB_FORM,
                last_activity_at=now,
                first_contacted_at=now,
            )
            for n, prospect in enumerate(prospects)
        )
        StageTransition.objects.bulk_create(
            StageTransition(lead=lead, to_stage=lead.stage, actor_label="Demo") for lead in leads
        )
    return cycles


def test_queries_do_not_grow_with_the_number_of_leads(
    staff_client, four_cycles, django_assert_max_num_queries
):
    client = staff_client("personal")

    with django_assert_max_num_queries(7):
        response = client.get(URL)

    assert response.status_code == 200
    rows = response.json()["historico"]
    assert [row["interesados"] for row in rows] == [PER_CYCLE] * 4
    assert all(row["postulantes"] == PER_CYCLE // 4 for row in rows)


@pytest.mark.slow
def test_overview_time(staff_client, four_cycles):
    client = staff_client("personal")
    client.get(URL)  # warm up

    started = time.perf_counter()
    response = client.get(URL)
    elapsed = time.perf_counter() - started

    assert response.status_code == 200
    within_budget(elapsed, BUDGET_SECONDS, "GET /api/v1/reports/overview/ with 4 x 1,000 leads")
