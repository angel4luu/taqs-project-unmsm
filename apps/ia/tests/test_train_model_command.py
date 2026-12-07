"""`train_model`: dry run, publish gate, errors (feature 002, Story 3, T041)."""

import io
import logging

import pytest
from django.core.management import CommandError, call_command

from apps.ia.models import ModelVersion
from apps.ia.selectors import active_model

pytestmark = pytest.mark.django_db


@pytest.fixture
def history(settings):
    settings.DEMO_DATA_ALLOWED = True
    call_command("seed_demo_history", "--per-cycle", "200", stdout=io.StringIO())


def run(*args):
    out = io.StringIO()
    call_command("train_model", *args, stdout=out)
    return out.getvalue()


@pytest.mark.usefixtures("history")
def test_dry_run_reports_and_publishes_nothing():
    output = run("--dry-run")

    assert "ROC AUC" in output
    assert "2026-II" in output
    assert ModelVersion.objects.count() == 0


@pytest.mark.usefixtures("history")
def test_passing_run_publishes_the_new_active_version(published_model):
    output = run()

    model = active_model()
    assert model != published_model
    assert model.card["datos"]["prueba"]["procesos"] == ["2026-II"]
    assert ModelVersion.objects.count() == 2
    assert model.version in output


@pytest.mark.usefixtures("history")
def test_run_that_fails_the_gate_keeps_the_previous_model(published_model, monkeypatch):
    monkeypatch.setattr("apps.ia.training.GATE_MARGIN", 1.0)  # nothing can beat baseline + 1

    with pytest.raises(CommandError, match="línea base"):
        run()

    assert active_model() == published_model
    assert ModelVersion.objects.count() == 1


def test_training_error_becomes_a_command_error():
    with pytest.raises(CommandError, match="al menos dos procesos"):
        run()


@pytest.mark.usefixtures("history")
def test_no_personal_data_in_output_or_logs(caplog):
    with caplog.at_level(logging.DEBUG):
        output = run("--dry-run")

    text = output + caplog.text
    assert "@example.invalid" not in text
    assert "PG-" not in text
