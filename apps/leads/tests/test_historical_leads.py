"""Inserting leads with their real historical dates (feature 002, research R7, T038)."""

import datetime as dt
import logging

import pytest
from django.core.exceptions import ValidationError

from apps.catalog.tests.factories import AdmissionCycleFactory
from apps.leads.domain import CreatedVia, LossReason, NoteKind, Stage
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition
from apps.leads.selectors import with_reached
from apps.leads.services import (
    HistoricalLead,
    HistoricalNote,
    HistoricalTransition,
    insert_historical_leads,
)
from apps.leads.tests.factories import LeadFactory

pytestmark = pytest.mark.django_db

T0 = dt.datetime(2025, 9, 1, 14, tzinfo=dt.UTC)


def at(hours):
    return T0 + dt.timedelta(hours=hours)


@pytest.fixture
def cycle():
    return AdmissionCycleFactory(code="2025-II")


def record(cycle, n=0, path=(Stage.NEW, Stage.CONTACTED), **changes):
    transitions = [
        HistoricalTransition(
            to_stage=stage,
            at=at(i * 24),
            loss_reason=LossReason.COST if stage == Stage.LOST else None,
        )
        for i, stage in enumerate(path)
    ]
    values = {
        "first_name": "Demo",
        "last_name": f"Sintético {n}",
        "email": f"demo{n}@example.invalid",
        "phone": None,
        "consent_at": T0,
        "consent_text_version": "demo-sintetico",
        "consent_source": "synthetic",
        "promo_opt_in": True,
        "program_code": "mia",
        "cycle": cycle,
        "channel": "facebook",
        "preferred_contact": "whatsapp",
        "message": "Quiero información",
        "created_via": CreatedVia.SYNTHETIC,
        "created_at": T0,
        "first_contacted_at": at(24) if len(path) > 1 else None,
        "transitions": transitions,
        "notes": [HistoricalNote(kind=NoteKind.WHATSAPP, at=at(24), body="Conversación.")],
    }
    values.update(changes)
    return HistoricalLead(**values)


def test_inserts_everything_with_historical_dates(cycle):
    path = (Stage.NEW, Stage.CONTACTED, Stage.ENROLLED, Stage.LOST)

    (lead,) = insert_historical_leads([record(cycle, path=path)])

    lead = Lead.objects.get(pk=lead.pk)
    assert lead.created_at == T0
    assert lead.first_contacted_at == at(24)
    assert lead.stage == Stage.LOST
    assert lead.loss_reason == LossReason.COST
    assert lead.cycle == cycle
    assert lead.program.code == "mia"
    assert lead.created_via == CreatedVia.SYNTHETIC
    assert lead.prospect.consent_source == "synthetic"
    transitions = list(lead.transitions.order_by("created_at"))
    assert [t.to_stage for t in transitions] == list(path)
    assert [t.created_at for t in transitions] == [at(0), at(24), at(48), at(72)]
    assert transitions[0].from_stage is None
    assert transitions[2].from_stage == Stage.CONTACTED
    assert [n.created_at for n in lead.notes.all()] == [at(24)]
    assert with_reached(Lead.objects.filter(pk=lead.pk)).get().applied is True


def test_public_ids_are_unique(cycle):
    leads = insert_historical_leads([record(cycle, n) for n in range(50)])

    ids = [lead.public_id for lead in leads]
    assert len(set(ids)) == 50
    assert all(i.startswith("PG-") and len(i) == 9 for i in ids)


def test_rows_that_existed_before_keep_their_dates(cycle):
    existing = LeadFactory()
    before = Lead.objects.get(pk=existing.pk).created_at

    insert_historical_leads([record(cycle)])

    assert Lead.objects.get(pk=existing.pk).created_at == before


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        pytest.param({"path": (Stage.NEW, Stage.ENROLLED)}, "etapa", id="move not allowed"),
        pytest.param({"path": (Stage.CONTACTED,)}, "etapa", id="does not start at new"),
        pytest.param({"path": ()}, "etapa", id="no transitions"),
        pytest.param({"consent_at": None}, "consentimiento", id="no consent"),
        pytest.param({"consent_text_version": ""}, "consentimiento", id="no consent version"),
        pytest.param({"email": None, "phone": None}, "contacto", id="no email or phone"),
    ],
)
def test_invalid_records_insert_nothing(cycle, changes, message):
    path = changes.pop("path", (Stage.NEW, Stage.CONTACTED))
    records = [record(cycle, 0), record(cycle, 1, path=path, **changes)]

    with pytest.raises(ValidationError, match=message):
        insert_historical_leads(records)

    assert not Lead.objects.filter(cycle=cycle).exists()
    assert not Prospect.objects.filter(email_normalized__endswith="@example.invalid").exists()


def test_lost_needs_a_reason(cycle):
    bad = record(cycle, path=(Stage.NEW, Stage.LOST))
    bad.transitions[-1].loss_reason = None

    with pytest.raises(ValidationError, match="motivo"):
        insert_historical_leads([bad])


def test_reason_only_on_lost(cycle):
    bad = record(cycle)
    bad.transitions[-1].loss_reason = LossReason.COST

    with pytest.raises(ValidationError, match="motivo"):
        insert_historical_leads([bad])


@pytest.mark.parametrize(
    "times",
    [
        pytest.param((0, 0), id="equal transition times"),
        pytest.param((24, 10), id="out of order"),
        pytest.param((-1, 24), id="before the lead was created"),
    ],
)
def test_transition_times_must_strictly_increase_from_creation(cycle, times):
    bad = record(cycle)
    for transition, hours in zip(bad.transitions, times, strict=True):
        transition.at = at(hours)

    with pytest.raises(ValidationError, match="fecha"):
        insert_historical_leads([bad])


def test_note_times_must_strictly_increase_from_creation(cycle):
    bad = record(cycle)
    bad.notes = [
        HistoricalNote(kind=NoteKind.CALL, at=at(5), body="Llamada."),
        HistoricalNote(kind=NoteKind.CALL, at=at(5), body="Otra."),
    ]

    with pytest.raises(ValidationError, match="fecha"):
        insert_historical_leads([bad])


def test_first_contact_before_creation_is_rejected(cycle):
    with pytest.raises(ValidationError, match="fecha"):
        insert_historical_leads([record(cycle, first_contacted_at=at(-2))])


def test_unknown_program_code_is_rejected(cycle):
    with pytest.raises(ValidationError, match="programa"):
        insert_historical_leads([record(cycle, program_code="nope")])


def test_no_program_is_allowed(cycle):
    (lead,) = insert_historical_leads([record(cycle, program_code=None)])

    assert Lead.objects.get(pk=lead.pk).program is None


def test_history_rows_are_labelled_with_their_origin(cycle):
    insert_historical_leads([record(cycle)])

    label = "Datos sintéticos (demo)"
    assert set(StageTransition.objects.values_list("actor_label", flat=True)) == {label}
    assert set(FollowUpNote.objects.values_list("author_label", flat=True)) == {label}
    assert not StageTransition.objects.filter(actor__isnull=False).exists()


def test_no_personal_data_in_logs(cycle, caplog):
    with caplog.at_level(logging.DEBUG):
        insert_historical_leads([record(cycle)])

    assert "demo0@example.invalid" not in caplog.text
    assert "Sintético" not in caplog.text
