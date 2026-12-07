"""Backend predictions equal the frontend's `modelo.ts` (feature 002, SC-002, FR-007, T017).

`frontend_cases.json` holds the outputs of the frontend's own `predecir()` for each lead, with
the frontend's `modelo.json` (see quickstart "Parity fixtures").
"""

import datetime as dt
import json

import pytest

from apps.ia.features import LeadFacts
from apps.ia.predictions import predict
from apps.ia.tests.conftest import FIXTURES

DATA = json.loads((FIXTURES / "frontend_cases.json").read_text(encoding="utf-8"))
NOW = dt.datetime.fromisoformat(DATA["now"])


def when(value):
    return dt.datetime.fromisoformat(value) if value else None


def to_facts(lead) -> LeadFacts:
    return LeadFacts(
        public_id="PG-PARITY",
        stage=lead["stage"],
        channel=lead["channel"],
        program_code=lead["program"],
        preferred_contact=lead["preferred_contact"],
        has_message=bool(lead["message"].strip()),
        promo_opt_in=lead["promo_opt_in"],
        created_at=when(lead["created_at"]),
        first_contacted_at=when(lead["first_contacted_at"]),
        # Only contact notes reach the backend facts; internal notes are filtered by the query.
        contact_times=tuple(when(t) for t in lead["contact_times"]),
    )


def test_fixture_covers_enough_cases():
    assert len(DATA["cases"]) >= 15


@pytest.mark.parametrize("case", DATA["cases"], ids=[c["lead"]["name"] for c in DATA["cases"]])
def test_matches_the_frontend(case, frontend_card):
    expected = case["expected"]

    result = predict(to_facts(case["lead"]), frontend_card, NOW)

    assert result["nivel"] == expected["nivel"]
    assert result["factores"] == expected["factores"]
    assert result.get("provisional") == expected.get("provisional")
    assert result["probabilidad"] == pytest.approx(expected["probabilidad"], abs=0.001)
    assert set(result) == set(expected)
