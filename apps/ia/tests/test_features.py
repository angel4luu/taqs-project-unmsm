"""The feature vector and factor texts, as `modelo.ts` computes them (feature 002, R5, T015)."""

import datetime as dt
import math

import pytest

from apps.ia.features import FEATURES, LeadFacts, factor_text, js_round, vector

NOW = dt.datetime(2026, 12, 7, 15, tzinfo=dt.UTC)
CREATED = dt.datetime(2026, 11, 1, 8, tzinfo=dt.UTC)


def facts(**changes):
    values = {
        "public_id": "PG-AAAAAA",
        "stage": "contacted",
        "channel": "web",
        "program_code": "mgti",
        "preferred_contact": "whatsapp",
        "has_message": True,
        "promo_opt_in": False,
        "created_at": CREATED,
        "first_contacted_at": None,
        "contact_times": (),
    }
    values.update(changes)
    return LeadFacts(**values)


def value(lead, name, now=NOW):
    return vector(lead, now)[FEATURES.index(name)]


def hours(h):
    return CREATED + dt.timedelta(hours=h)


def test_twenty_two_floats_in_contract_order():
    result = vector(facts(), NOW)

    assert len(result) == 22
    assert all(isinstance(v, float) for v in result)
    assert FEATURES[0] == "canal_facebook" and FEATURES[-1] == "contactos_14d"


@pytest.mark.parametrize(
    ("first_contact", "expected_hours"),
    [
        pytest.param(hours(31), 31, id="contacted within window"),
        pytest.param(hours(0.5), 0.5, id="under one hour"),
        pytest.param(None, 336, id="never contacted, mature: capped at the window"),
        pytest.param(hours(16 * 24), 336, id="contacted after day 14"),
        pytest.param(hours(-1), 0, id="contact before creation never goes negative"),
    ],
)
def test_hours_to_first_contact(first_contact, expected_hours):
    lead = facts(first_contacted_at=first_contact)

    assert value(lead, "log_horas_primera_respuesta") == pytest.approx(math.log1p(expected_hours))


def test_young_lead_without_contact_counts_hours_until_now():
    lead = facts(created_at=NOW - dt.timedelta(hours=40))

    assert value(lead, "log_horas_primera_respuesta") == pytest.approx(math.log1p(40))


def test_contacts_counted_in_the_first_fourteen_days_and_capped_at_four():
    inside = [hours(h) for h in (1, 24, 48, 72, 96, 120)]
    after = [hours(15 * 24)]

    assert value(facts(contact_times=tuple(inside[:2] + after)), "contactos_14d") == 2
    assert value(facts(contact_times=tuple(inside)), "contactos_14d") == 4
    assert value(facts(contact_times=(hours(-1),)), "contactos_14d") == 0


def test_contacts_after_now_do_not_count():
    lead = facts(
        created_at=NOW - dt.timedelta(days=2), contact_times=(NOW + dt.timedelta(hours=1),)
    )

    assert value(lead, "contactos_14d") == 0


@pytest.mark.parametrize("program", [None, "mxx", ""])
def test_missing_or_unknown_program_is_orientacion(program):
    lead = facts(program_code=program)

    assert value(lead, "programa_orientacion") == 1
    assert sum(value(lead, f"programa_{p}") for p in ("mgti", "msw", "mia")) == 0


def test_unknown_channel_or_contact_method_contributes_zeros():
    lead = facts(channel="front_desk", preferred_contact="fax")
    result = vector(lead, NOW)

    assert sum(result[0:7]) == 0
    assert sum(result[15:18]) == 0


def test_one_hot_groups_and_flags():
    lead = facts(
        channel="referral", program_code="ddt", preferred_contact="phone", promo_opt_in=True
    )

    assert value(lead, "canal_referral") == 1
    assert value(lead, "programa_ddt") == 1
    assert value(lead, "medio_phone") == 1
    assert value(lead, "dejo_mensaje") == 1
    assert value(lead, "acepta_promociones") == 1
    assert value(facts(has_message=False), "dejo_mensaje") == 0


@pytest.mark.parametrize(
    ("x", "digits", "expected"),
    [(0.125, 2, 0.13), (2.5, 0, 3), (-0.125, 2, -0.12), (0.2524, 3, 0.252), (1, 3, 1)],
)
def test_js_round_is_half_up_like_math_round(x, digits, expected):
    assert js_round(x, digits) == expected


LABELS = {"canal_web": "Llegó por la web", "contactos_14d": "Conversaciones", "dejo_mensaje": "X"}


@pytest.mark.parametrize(
    ("name", "val", "expected"),
    [
        ("log_horas_primera_respuesta", math.log1p(31), "Primera respuesta en 31 h"),
        ("log_horas_primera_respuesta", math.log1p(2.5), "Primera respuesta en 3 h"),
        ("log_horas_primera_respuesta", math.log1p(0.5), "Respondido en menos de 1 h"),
        ("contactos_14d", 2, "2 conversación(es) en sus primeros 14 días"),
        ("contactos_14d", 0, "Aún sin conversaciones"),
        ("dejo_mensaje", 0, "No dejó mensaje"),
        ("dejo_mensaje", 1, "X"),
        ("acepta_promociones", 0, "No aceptó novedades"),
        ("canal_web", 1, "Llegó por la web"),
    ],
)
def test_factor_texts(name, val, expected):
    assert factor_text(name, val, LABELS) == expected


def test_labels_match_the_frontend_model_file():
    import json

    from apps.ia.features import LABELS
    from apps.ia.tests.conftest import FIXTURES

    frontend = json.loads((FIXTURES / "model_labels.json").read_text(encoding="utf-8"))

    assert LABELS == frontend
    assert list(LABELS) == list(FEATURES)
