"""Fixtures for the admission assistant. Reuses 001's user and catalog factories."""

import json
from pathlib import Path

import pytest

from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import AdmissionCycle
from apps.catalog.tests.factories import ProgramFactory
from apps.ia.tests import fakes


@pytest.fixture(autouse=True)
def no_live_provider(settings):
    """No test can reach Gemini: no key, gates closed, provider disabled unless faked."""
    settings.GEMINI_API_KEY = ""
    settings.ASSISTANT_GEMINI_ENABLED = False
    settings.ASSISTANT_GEMINI_APPROVED = False
    settings.ASSISTANT_PROVIDER = "apps.ia.providers.default_provider"
    yield
    fakes.ACTIVE = None


@pytest.fixture
def fake_provider(settings):
    """A recording fake installed as the provider. Tune `.answer`, `.error`, token counts."""
    fake = fakes.FakeProvider()
    fakes.ACTIVE = fake
    settings.ASSISTANT_PROVIDER = fakes.FACTORY_PATH
    return fake


@pytest.fixture
def active_program(db):
    return ProgramFactory(
        code="mtest",
        name="Maestría de Prueba en Datos",
        area="Datos",
        description="Programa de prueba sobre ciencia de datos.",
    )


@pytest.fixture
def inactive_program(db):
    return ProgramFactory(code="mold", name="Maestría Cerrada de Prueba", active=False)


@pytest.fixture
def no_current_cycle(db):
    """No admission cycle is current, so dates are unavailable."""
    AdmissionCycle.objects.filter(is_current=True).update(is_current=False)


@pytest.fixture
def director(db):
    return UserFactory(director=True)


@pytest.fixture
def personal(db):
    return UserFactory(personal=True)


@pytest.fixture
def admission_fact(db, director):
    """`admission_fact(approved=True, **fields)` → an `AdmissionFact` (model added in T020)."""
    import datetime

    from django.utils import timezone

    from apps.ia.models import AdmissionFact

    def make(approved=True, **fields):
        values = {
            "topic": "requirements",
            "title": "Requisitos de maestría",
            "body": "Grado de bachiller y documentos publicados en la guía de admisión.",
            "source_url": "https://posgrado.unmsm.edu.pe/",
            "source_title": "Unidad de Posgrado UNMSM",
            "source_checked_at": datetime.date(2026, 11, 30),
            "active": True,
        }
        values.update(fields)
        if approved:
            values.setdefault("approved_at", timezone.now())
            values.setdefault("approved_by", director)
        return AdmissionFact.objects.create(**values)

    return make


# Feature 002: the frontend's own model file (commit 577713f) is the reference card.
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def frontend_card():
    """A fresh copy of the frontend's `modelo.json` card; safe to change in a test."""
    return json.loads((FIXTURES / "frontend_model.json").read_text(encoding="utf-8"))


@pytest.fixture
def published_model(db, frontend_card):
    """The frontend's card published as the active model version."""
    from apps.ia.services import publish_model

    return publish_model(frontend_card)
