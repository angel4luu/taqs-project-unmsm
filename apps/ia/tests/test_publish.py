"""Model versions: publish, one active, atomic switch (feature 002, R2, T009)."""

import copy

import pytest
from django.db import IntegrityError, transaction

from apps.ia.models import ModelVersion
from apps.ia.selectors import active_model
from apps.ia.services import publish_model

pytestmark = pytest.mark.django_db


def newer(card, version="20261206-1530", entrenado="2026-12-06T15:30:00+00:00"):
    card = copy.deepcopy(card)
    card["version"], card["entrenado"] = version, entrenado
    return card


def test_no_model_yet():
    assert active_model() is None


def test_publish_inserts_the_active_version(frontend_card):
    model = publish_model(frontend_card)

    assert model.is_active
    assert model.version == "20261130-2020"
    assert model.trained_at.isoformat() == "2026-11-30T20:20:09+00:00"
    assert model.card == frontend_card
    assert active_model() == model


def test_second_publish_keeps_both_and_activates_the_newest(frontend_card):
    first = publish_model(frontend_card)
    second = publish_model(newer(frontend_card))

    first.refresh_from_db()
    assert not first.is_active
    assert second.is_active
    assert ModelVersion.objects.count() == 2
    assert active_model() == second
    assert first.card == frontend_card  # the old card is never edited


def test_database_allows_only_one_active_row(frontend_card):
    publish_model(frontend_card)

    with pytest.raises(IntegrityError), transaction.atomic():
        ModelVersion.objects.create(
            version="20261206-1530",
            trained_at="2026-12-06T15:30:00Z",
            card=frontend_card,
            is_active=True,
        )


def test_invalid_card_is_rejected_and_the_active_model_stays(frontend_card):
    current = publish_model(frontend_card)
    broken = newer(frontend_card)
    del broken["parametros"]

    with pytest.raises(ValueError):
        publish_model(broken)

    assert active_model() == current
    assert ModelVersion.objects.count() == 1


def test_duplicate_version_fails_and_the_active_model_stays(frontend_card):
    current = publish_model(frontend_card)

    with pytest.raises(IntegrityError):
        publish_model(frontend_card)

    assert active_model() == current
