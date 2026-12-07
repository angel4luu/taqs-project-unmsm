"""Seeding and training at full size (feature 002, SC-003, SC-005, T046).

Marked `slow`: the time budget fails locally and only warns on CI runners.
"""

import io
import time

import pytest
from django.core.management import call_command

from apps.ia.selectors import active_model
from apps.ia.training import GATE_MARGIN
from tests.contract.test_performance import within_budget

pytestmark = pytest.mark.django_db

BUDGET_SECONDS = 120  # SC-005


@pytest.mark.slow
def test_full_size_seed_and_training(settings, staff_client, current_cycle):
    settings.DEMO_DATA_ALLOWED = True

    started = time.perf_counter()
    call_command("seed_demo_history", stdout=io.StringIO())
    call_command("train_model", stdout=io.StringIO())
    elapsed = time.perf_counter() - started

    card = active_model().card
    assert card["datos"]["entrenamiento"]["n"] == 2000
    assert card["datos"]["prueba"]["n"] == 1000
    rows = {row["modelo"]: row["roc_auc"] for row in card["comparacion"]}
    assert rows["Regresión logística"] >= rows["Línea base (todos = tasa promedio)"] + GATE_MARGIN
    history = staff_client().get("/api/v1/reports/overview/").json()["historico"]
    past = [row for row in history if not row["vigente"]]
    assert [row["proceso"] for row in past] == ["2025-II", "2026-I", "2026-II"]
    assert all(row["sintetico"] for row in past)
    assert [row["conversion"] for row in past] == [24.1, 26.2, 26.8]
    within_budget(elapsed, BUDGET_SECONDS, "seed_demo_history + train_model, 3 x 1,000 leads")
