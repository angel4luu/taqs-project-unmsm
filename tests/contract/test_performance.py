"""The lead list stays a fixed number of queries at a full cycle's size (SC-007, SC-002).

The query count is the CI gate. The timings are marked `slow`: they fail locally, but only warn
on CI runners (the `CI` environment variable), whose speed varies. They are measured for real on
the warm Docker stack during T079 (quickstart "Validation log").
"""

import os
import time
import warnings

import pytest
from django.utils import timezone

from apps.catalog.models import Program
from apps.leads.domain import Channel, ConsentSource, CreatedVia, NoteKind, Stage
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition
from apps.leads.tests.factories import _public_id

pytestmark = pytest.mark.django_db

LEADS = 1_000
PER_LEAD = 3
# Leads (with prospect and program joined), their notes, their transitions.
DATA_QUERIES = 3
# JWT authentication loads the user, and the staff permission reads the user's groups.
AUTH_QUERIES = 2
LIST_BUDGET_SECONDS = 2.0  # SC-007
REGISTRATION_BUDGET_SECONDS = 1.0  # SC-002


@pytest.fixture
def full_cycle(current_cycle):
    """1,000 leads in the current cycle, each with 3 notes and 3 transitions."""
    now = timezone.now()
    programs = list(Program.objects.all())
    prospects = Prospect.objects.bulk_create(
        Prospect(
            first_name="Interesado",
            last_name=f"Demo {n}",
            email_normalized=f"perf{n}@example.test",
            phone_e164=f"+519{n:08d}",
            consent_at=now,
            consent_text_version="v1-2026-11",
            consent_source=ConsentSource.WEB_FORM,
        )
        for n in range(LEADS)
    )
    leads = Lead.objects.bulk_create(
        Lead(
            public_id=_public_id(500_000 + n),
            prospect=prospect,
            program=programs[n % len(programs)],
            cycle=current_cycle,
            stage=Stage.FOLLOW_UP,
            channel=Channel.WEB,
            created_via=CreatedVia.WEB_FORM,
            last_activity_at=now,
            first_contacted_at=now,
        )
        for n, prospect in enumerate(prospects)
    )
    path = [(None, Stage.NEW), (Stage.NEW, Stage.CONTACTED), (Stage.CONTACTED, Stage.FOLLOW_UP)]
    StageTransition.objects.bulk_create(
        StageTransition(lead=lead, from_stage=before, to_stage=after, actor_label="Demo")
        for lead in leads
        for before, after in path
    )
    FollowUpNote.objects.bulk_create(
        FollowUpNote(lead=lead, kind=NoteKind.CALL, body=f"Nota {n}", author_label="Demo")
        for lead in leads
        for n in range(PER_LEAD)
    )
    return leads


def within_budget(seconds, budget, what):
    """Fails over budget, except on CI runners, where it only warns."""
    if seconds < budget:
        return
    message = f"{what} took {seconds:.2f} s (budget {budget} s)"
    if os.environ.get("CI"):
        warnings.warn(message, stacklevel=2)
    else:
        pytest.fail(message)


def test_list_queries_do_not_grow_with_the_number_of_leads(
    staff_client, full_cycle, django_assert_num_queries
):
    client = staff_client("personal")

    with django_assert_num_queries(DATA_QUERIES + AUTH_QUERIES) as captured:
        response = client.get("/api/v1/leads/")

    assert response.status_code == 200
    tables = [query["sql"].split(" FROM ", 1)[1].split()[0] for query in captured]
    assert tables == [
        '"accounts_user"',
        '"auth_group"',
        '"leads_lead"',
        '"leads_followupnote"',
        '"leads_stagetransition"',
    ]
    body = response.json()
    assert len(body) == LEADS
    assert all(len(lead["notes"]) == PER_LEAD for lead in body)
    assert all(len(lead["transitions"]) == PER_LEAD for lead in body)


@pytest.mark.slow
def test_list_time(staff_client, full_cycle):
    client = staff_client("personal")
    client.get("/api/v1/leads/")  # warm up

    started = time.perf_counter()
    response = client.get("/api/v1/leads/")
    elapsed = time.perf_counter() - started

    assert response.status_code == 200
    within_budget(elapsed, LIST_BUDGET_SECONDS, "GET /api/v1/leads/ with 1,000 leads")


@pytest.mark.slow
@pytest.mark.usefixtures("fake_turnstile")
def test_registration_time(api_client, current_cycle):
    body = {
        "first_name": "Ana",
        "last_name": "Prueba",
        "email": "ana.prueba@example.test",
        "phone": "987654321",
        "program": "mia",
        "channel": "web",
        "preferred_contact": "whatsapp",
        "consent": True,
        "turnstile_token": "XXXX.DUMMY.TOKEN.XXXX",
    }

    started = time.perf_counter()
    response = api_client.post("/api/v1/registrations/", body, format="json")
    elapsed = time.perf_counter() - started

    assert response.status_code == 201
    within_budget(elapsed, REGISTRATION_BUDGET_SECONDS, "POST /api/v1/registrations/")


def test_the_fixture_has_the_expected_size(full_cycle):
    assert Lead.objects.count() == LEADS
    assert FollowUpNote.objects.count() == LEADS * PER_LEAD
    assert StageTransition.objects.count() == LEADS * PER_LEAD
