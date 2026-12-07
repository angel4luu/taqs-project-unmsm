"""Predictions for a full cycle stay within budget (feature 002, SC-004, T027).

Reuses the 001 performance fixture: 1,000 current-cycle leads with 3 contact notes each. The
query count is the CI gate; the timing is `slow` (fails locally, warns on CI runners).
"""

import time

import pytest

from tests.contract import test_performance
from tests.contract.test_performance import within_budget

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("full_cycle")]

# 1,000 current-cycle leads with 3 contact notes each (the 001 fixture).
full_cycle = test_performance.full_cycle

URL = "/api/v1/ia/predictions/"
BUDGET_SECONDS = 2.0  # SC-004
# JWT user, staff groups, active model, current cycle, lead facts.
QUERIES = 5


def test_queries_do_not_grow_with_the_number_of_leads(
    staff_client, published_model, django_assert_num_queries
):
    client = staff_client("personal")

    with django_assert_num_queries(QUERIES):
        response = client.get(URL)

    assert response.status_code == 200
    assert len(response.json()["leads"]) == 1_000


@pytest.mark.slow
def test_predictions_time(staff_client, published_model):
    client = staff_client("personal")
    client.get(URL)  # warm up

    started = time.perf_counter()
    response = client.get(URL)
    elapsed = time.perf_counter() - started

    assert response.status_code == 200
    within_budget(elapsed, BUDGET_SECONDS, "GET /api/v1/ia/predictions/ with 1,000 leads")
