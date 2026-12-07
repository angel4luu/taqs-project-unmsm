"""Training: dataset split, metrics, card (feature 002, Story 3, research R4, T040)."""

import io
import json

import pytest
from django.core.management import call_command

from apps.ia.features import FEATURES
from apps.ia.model_card import validate_card
from apps.ia.tests.conftest import FIXTURES
from apps.ia.training import BASELINE_NAME, TrainingError, train
from apps.leads.domain import CreatedVia
from apps.leads.models import Lead
from apps.reporting.tests.factories import lead_in

pytestmark = pytest.mark.django_db

LABELS = json.loads((FIXTURES / "model_labels.json").read_text(encoding="utf-8"))


def seed(settings, per_cycle=200):
    settings.DEMO_DATA_ALLOWED = True
    call_command("seed_demo_history", "--per-cycle", str(per_cycle), stdout=io.StringIO())


@pytest.fixture
def history(settings):
    seed(settings)


@pytest.fixture
def result(history):
    return train(seed=0)


def test_needs_two_closed_cycles(settings, current_cycle):
    lead_in(current_cycle)  # the current cycle never counts

    with pytest.raises(TrainingError, match="al menos dos procesos"):
        train()


def test_needs_enough_applicants_and_non_applicants(settings):
    seed(settings, per_cycle=50)  # about 13 applicants per cycle

    with pytest.raises(TrainingError, match="postulantes"):
        train()


def test_most_recent_closed_cycle_is_the_test_set(result):
    data = result.card["datos"]

    assert data["entrenamiento"]["procesos"] == ["2025-II", "2026-I"]
    assert data["prueba"]["procesos"] == ["2026-II"]
    assert data["entrenamiento"]["n"] == 400
    assert data["prueba"]["n"] == 200
    assert data["entrenamiento"]["tasa_postulacion"] == round((48 + 52) / 400, 3)
    assert data["prueba"]["tasa_postulacion"] == round(54 / 200, 3)


def test_current_cycle_leads_are_ignored(history, current_cycle):
    lead_in(current_cycle)

    assert train(seed=0).card["datos"]["prueba"]["procesos"] == ["2026-II"]


def test_card_is_valid_and_complete(result):
    card = result.card

    validate_card(card)
    assert card["algoritmo"] == "Regresión logística (scikit-learn)"
    assert card["objetivo"] == "Probabilidad de que el interesado postule (llegue a Inscrito)"
    assert card["parametros"]["variables"] == list(FEATURES)
    assert 0 <= card["umbral"] <= 1 and round(card["umbral"], 2) == card["umbral"]


def test_comparison_and_baseline(result):
    rows = {row["modelo"]: row for row in result.card["comparacion"]}

    assert list(rows) == ["Regresión logística", "Random Forest", BASELINE_NAME]
    assert rows["Regresión logística"]["elegido"] is True
    baseline = rows[BASELINE_NAME]
    assert baseline["roc_auc"] == 0.5
    assert (baseline["precision"], baseline["recall"], baseline["f1"]) == (0, 0, 0)
    assert result.card["metricas"]["roc_auc"] == rows["Regresión logística"]["roc_auc"]


def test_roc_curve_is_bounded_and_anchored(result):
    curve = result.card["curva_roc"]

    assert len(curve) <= 25
    assert curve[0] == {"fpr": 0.0, "tpr": 0.0}
    assert curve[-1] == {"fpr": 1.0, "tpr": 1.0}


def test_importance_lists_every_variable_with_its_label(result):
    importance = result.card["importancia"]

    assert {row["variable"] for row in importance} == set(FEATURES)
    assert all(row["etiqueta"] == LABELS[row["variable"]] for row in importance)
    weights = [abs(row["peso"]) for row in importance]
    assert weights == sorted(weights, reverse=True)


def test_synthetic_data_is_declared(result):
    assert result.card["datos"]["origen"].startswith("sintético calibrado")


def test_real_data_is_declared(history):
    Lead.objects.update(created_via=CreatedVia.IMPORT)

    assert train(seed=0).card["datos"]["origen"] == "datos reales de la Unidad de Posgrado"


def test_beats_the_baseline_on_synthetic_history(result):
    assert result.passes_gate
    assert result.model_auc >= result.baseline_auc + 0.05


def test_same_data_and_seed_give_the_same_card(history):
    first, second = train(seed=0).card, train(seed=0).card
    for card in (first, second):
        card.pop("version"), card.pop("entrenado")

    assert first == second
