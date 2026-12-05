"""`change_stage`: the only way a lead moves in the funnel (R7)."""

import threading
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.core.exceptions import InvalidTransition
from apps.leads.domain import LossReason, Stage
from apps.leads.models import Lead
from apps.leads.services import change_stage
from apps.leads.tests.factories import LeadFactory, StageTransitionFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def actor():
    return UserFactory(personal=True, display_name="Mesa de admisión")


def make_lead(stage=Stage.NEW, **fields):
    loss = {"loss_reason": LossReason.COST} if stage == Stage.LOST else {}
    lead = LeadFactory(stage=stage, **loss, **fields)
    StageTransitionFactory(lead=lead, to_stage=stage)
    return lead


def test_an_allowed_move_appends_a_transition(actor):
    lead = make_lead()

    result = change_stage(lead.public_id, Stage.CONTACTED, actor=actor)

    assert result.stage == Stage.CONTACTED
    transition = lead.transitions.latest("created_at", "id")
    assert (transition.from_stage, transition.to_stage) == (Stage.NEW, Stage.CONTACTED)
    assert transition.actor == actor
    assert transition.actor_label == "Mesa de admisión"


def test_the_stage_always_matches_the_latest_transition(actor):
    lead = make_lead()
    for stage in (Stage.CONTACTED, Stage.FOLLOW_UP, Stage.ENROLLED, Stage.EXAM):
        change_stage(lead.public_id, stage, actor=actor)
        lead.refresh_from_db()
        assert lead.stage == lead.transitions.latest("created_at", "id").to_stage


def test_the_first_move_out_of_new_sets_first_contacted_at_once(actor):
    lead = make_lead()

    change_stage(lead.public_id, Stage.CONTACTED, actor=actor)
    lead.refresh_from_db()
    first = lead.first_contacted_at
    assert first is not None

    change_stage(lead.public_id, Stage.FOLLOW_UP, actor=actor)
    lead.refresh_from_db()
    assert lead.first_contacted_at == first


def test_first_contacted_at_is_not_overwritten_when_reopening_from_new(actor):
    earlier = timezone.now() - timedelta(days=2)
    lead = make_lead(first_contacted_at=earlier)

    change_stage(lead.public_id, Stage.CONTACTED, actor=actor)

    lead.refresh_from_db()
    assert lead.first_contacted_at == earlier


def test_lost_without_a_reason_is_rejected_and_changes_nothing(actor):
    lead = make_lead()

    with pytest.raises(ValidationError) as error:
        change_stage(lead.public_id, Stage.LOST, actor=actor)

    assert "Indica el motivo de no conversión" in str(error.value)
    lead.refresh_from_db()
    assert lead.stage == Stage.NEW
    assert lead.transitions.count() == 1


def test_lost_with_a_reason_stores_it_and_clears_the_follow_up(actor):
    lead = make_lead(follow_up_at=timezone.now() + timedelta(days=3))

    change_stage(lead.public_id, Stage.LOST, actor=actor, loss_reason=LossReason.COST)

    lead.refresh_from_db()
    assert (lead.stage, lead.loss_reason, lead.follow_up_at) == (Stage.LOST, "cost", None)
    assert lead.transitions.latest("created_at", "id").loss_reason == "cost"


def test_an_unknown_loss_reason_is_rejected(actor):
    lead = make_lead()

    with pytest.raises(ValidationError):
        change_stage(lead.public_id, Stage.LOST, actor=actor, loss_reason="aburrimiento")


def test_admitted_clears_the_follow_up(actor):
    lead = make_lead(Stage.INTERVIEW, follow_up_at=timezone.now() + timedelta(days=1))

    change_stage(lead.public_id, Stage.ADMITTED, actor=actor)

    lead.refresh_from_db()
    assert (lead.stage, lead.follow_up_at) == (Stage.ADMITTED, None)


def test_an_empty_loss_reason_on_other_moves_is_none(actor):
    lead = make_lead()

    change_stage(lead.public_id, Stage.CONTACTED, actor=actor, loss_reason="")

    lead.refresh_from_db()
    assert lead.loss_reason is None
    assert lead.transitions.latest("created_at", "id").loss_reason is None


def test_a_loss_reason_is_dropped_on_other_moves(actor):
    lead = make_lead()

    change_stage(lead.public_id, Stage.CONTACTED, actor=actor, loss_reason=LossReason.COST)

    lead.refresh_from_db()
    assert lead.loss_reason is None
    assert lead.transitions.latest("created_at", "id").loss_reason is None


def test_reopening_a_lost_lead_clears_the_loss_reason(actor):
    lead = make_lead(Stage.LOST)

    change_stage(lead.public_id, Stage.FOLLOW_UP, actor=actor)

    lead.refresh_from_db()
    assert (lead.stage, lead.loss_reason) == (Stage.FOLLOW_UP, None)


@pytest.mark.parametrize(
    ("stage", "target", "message"),
    [
        (Stage.NEW, Stage.ENROLLED, "No se puede mover de «Nuevo» a «Inscrito»."),
        (Stage.ADMITTED, Stage.FOLLOW_UP, "No se puede mover de «Admitido» a «En seguimiento»."),
        (Stage.CONTACTED, Stage.CONTACTED, "No se puede mover de «Contactado» a «Contactado»."),
    ],
)
def test_a_disallowed_move_raises_and_changes_nothing(actor, stage, target, message):
    lead = make_lead(stage)
    before = lead.last_activity_at

    with pytest.raises(InvalidTransition) as error:
        change_stage(lead.public_id, target, actor=actor, loss_reason=LossReason.COST)

    assert str(error.value.detail) == message
    lead.refresh_from_db()
    assert lead.stage == stage
    assert lead.last_activity_at == before
    assert lead.transitions.count() == 1


def test_a_move_updates_last_activity(actor):
    lead = make_lead(last_activity_at=timezone.now() - timedelta(days=5))
    before = lead.last_activity_at

    change_stage(lead.public_id, Stage.CONTACTED, actor=actor)

    lead.refresh_from_db()
    assert lead.last_activity_at > before


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_concurrent_moves_are_serialized(actor):
    lead = make_lead()
    ready = threading.Barrier(2)
    outcomes = []

    def move(target):
        try:
            ready.wait()
            change_stage(lead.public_id, target, actor=actor, loss_reason=LossReason.COST)
            outcomes.append(("ok", target))
        except InvalidTransition:
            outcomes.append(("conflict", target))
        finally:
            connection.close()

    threads = [threading.Thread(target=move, args=(Stage.CONTACTED,)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # The second move is validated against the first one's result: contacted → contacted.
    assert sorted(kind for kind, _ in outcomes) == ["conflict", "ok"]
    lead = Lead.objects.get(pk=lead.pk)
    assert lead.stage == Stage.CONTACTED
    assert lead.transitions.count() == 2
