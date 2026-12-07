"""Prediction rules for one lead (feature 002, data-model §3.1, T018)."""

import datetime as dt
import math

import pytest

from apps.ia.features import FEATURES, LeadFacts
from apps.ia.predictions import predict

NOW = dt.datetime(2026, 12, 7, 15, tzinfo=dt.UTC)


def facts(stage="contacted", age_days=30, **changes):
    values = {
        "public_id": "PG-AAAAAA",
        "stage": stage,
        "channel": "web",
        "program_code": "mgti",
        "preferred_contact": "whatsapp",
        "has_message": True,
        "promo_opt_in": False,
        "created_at": NOW - dt.timedelta(days=age_days),
        "first_contacted_at": None,
        "contact_times": (),
    }
    values.update(changes)
    return LeadFacts(**values)


def flat_card(card, intercept, rate=0.25, **coefficients):
    """A card whose probability is sigmoid(intercept), plus chosen standardized contributions."""
    params = card["parametros"]
    params["coeficientes"] = [0.0] * len(FEATURES)
    params["media"] = [0.0] * len(FEATURES)
    params["desviacion"] = [1.0] * len(FEATURES)
    params["intercepto"] = intercept
    for name, coef in coefficients.items():
        params["coeficientes"][FEATURES.index(name)] = coef
    card["datos"]["entrenamiento"]["tasa_postulacion"] = rate
    return card


def logit(p):
    return math.log(p / (1 - p))


@pytest.mark.parametrize("stage", ["enrolled", "exam", "interview", "admitted"])
def test_applied_stages_show_postulo(stage, frontend_card):
    assert predict(facts(stage), frontend_card, NOW) == {
        "probabilidad": 1,
        "nivel": "postuló",
        "factores": [],
    }


def test_lost_shows_cerrado(frontend_card):
    assert predict(facts("lost"), frontend_card, NOW) == {
        "probabilidad": 0,
        "nivel": "cerrado",
        "factores": [],
    }


@pytest.mark.parametrize(
    ("probability", "level"),
    [(0.4, "alta"), (0.399, "media"), (0.2, "media"), (0.199, "baja"), (0.9, "alta")],
)
def test_level_thresholds(probability, level, frontend_card):
    card = flat_card(frontend_card, logit(probability))

    result = predict(facts(), card, NOW)

    assert result["nivel"] == level
    assert result["probabilidad"] == round(probability, 3)
    assert result["provisional"] is False


@pytest.mark.parametrize("age_days", [0, 3.5, 7, 13.9])
def test_young_leads_blend_toward_the_training_rate(age_days, frontend_card):
    card = flat_card(frontend_card, logit(0.6), rate=0.2)
    w = age_days / 14

    result = predict(facts(age_days=age_days), card, NOW)

    assert result["provisional"] is True
    assert result["probabilidad"] == pytest.approx(w * 0.6 + (1 - w) * 0.2, abs=0.0005)


def test_level_uses_the_blended_probability(frontend_card):
    card = flat_card(frontend_card, logit(0.6), rate=0.1)  # model says alta, day 0 says 0.1

    result = predict(facts(age_days=0), card, NOW)

    assert result["nivel"] == "baja"


def test_lead_of_exactly_fourteen_days_is_not_provisional(frontend_card):
    assert predict(facts(age_days=14), frontend_card, NOW)["provisional"] is False


def test_factors_threshold_order_absent_categories_and_limit(frontend_card):
    card = flat_card(
        frontend_card,
        0.0,
        dejo_mensaje=0.3,  # has message: +0.30
        acepta_promociones=-0.5,  # no promotions: 0 contribution (value 0, mean 0)
        canal_web=0.09,  # +0.09, just above the threshold
        canal_facebook=-2.0,  # absent category, contribution 0
        programa_mgti=-0.079,  # below the threshold
        medio_whatsapp=1.0,
        contactos_14d=-0.2,  # 0 contacts: contribution 0
        log_horas_primera_respuesta=-0.1,  # log1p(336) * -0.1 = -0.58
    )

    factors = predict(facts(), card, NOW)["factores"]

    assert [f["factor"] for f in factors] == [
        "Prefiere WhatsApp",
        "Primera respuesta en 336 h",
        "Dejó un mensaje con su consulta",
        "Llegó por la web",
    ]
    assert [f["efecto"] for f in factors] == ["sube", "baja", "sube", "sube"]
    assert [f["peso"] for f in factors] == [1.0, -0.58, 0.3, 0.09]


def test_no_promotions_factor_text(frontend_card):
    card = flat_card(frontend_card, 0.0, acepta_promociones=1.0)
    card["parametros"]["media"][FEATURES.index("acepta_promociones")] = 0.5

    factors = predict(facts(promo_opt_in=False), card, NOW)["factores"]

    assert factors == [{"factor": "No aceptó novedades", "efecto": "baja", "peso": -0.5}]


def test_unknown_categories_contribute_nothing(frontend_card):
    known = predict(facts(channel="web"), frontend_card, NOW)
    unknown = predict(facts(channel="front_desk"), frontend_card, NOW)

    assert "Llegó por la web" not in [f["factor"] for f in unknown["factores"]]
    assert unknown["probabilidad"] != known["probabilidad"]
