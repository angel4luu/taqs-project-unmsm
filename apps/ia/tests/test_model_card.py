"""Card validation before publishing (feature 002, data-model §1.1, T011)."""

import pytest

from apps.ia.features import FEATURES
from apps.ia.model_card import validate_card


def test_the_frontend_card_is_valid(frontend_card):
    validate_card(frontend_card)


def test_features_match_the_contract_order(frontend_card):
    assert list(FEATURES) == frontend_card["parametros"]["variables"]
    assert len(FEATURES) == 22


def _break(card, change):
    change(card)
    with pytest.raises(ValueError):
        validate_card(card)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda c: c.pop("curva_roc"), id="missing key"),
        pytest.param(lambda c: c["parametros"]["variables"].reverse(), id="feature order"),
        pytest.param(lambda c: c["parametros"]["media"].pop(), id="short means"),
        pytest.param(lambda c: c["parametros"]["coeficientes"].append(0.1), id="long coefs"),
        pytest.param(lambda c: c["parametros"]["desviacion"].__setitem__(0, 0), id="zero std"),
        pytest.param(lambda c: c["parametros"].__setitem__("intercepto", "x"), id="intercept"),
        pytest.param(lambda c: c.__setitem__("ventana_dias", 7), id="window"),
        pytest.param(lambda c: c.__setitem__("umbral", 1.5), id="threshold"),
        pytest.param(lambda c: c["metricas"].__setitem__("roc_auc", 1.2), id="metric range"),
        pytest.param(lambda c: c["importancia"].pop(), id="importance incomplete"),
        pytest.param(lambda c: c["importancia"][0].__setitem__("etiqueta", ""), id="empty label"),
        pytest.param(
            lambda c: [row.__setitem__("elegido", True) for row in c["comparacion"]],
            id="two chosen",
        ),
        pytest.param(
            lambda c: c["metricas"]["matriz_confusion"].__setitem__("vp", 1), id="matrix sum"
        ),
        pytest.param(lambda c: c.__setitem__("version", "2026-12-06 15:30"), id="version format"),
    ],
)
def test_invalid_cards_are_rejected(frontend_card, change):
    _break(frontend_card, change)
