"""Which stages a lead reached, corrections excluded (feature 002, research R6, T006).

A lead reached stage S when it has a non-correction transition into S or a later funnel stage
that the next transition does not correct. Applied = reached `enrolled`; admitted = reached
`admitted`.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.leads.domain import LossReason, Stage
from apps.leads.models import Lead
from apps.leads.selectors import with_reached
from apps.leads.tests.factories import LeadFactory, StageTransitionFactory

pytestmark = pytest.mark.django_db


def history(*steps):
    """A lead with these transitions, in order. A step is a stage or (stage, is_correction)."""
    lead = LeadFactory()
    previous = None
    for step in steps:
        stage, correction = step if isinstance(step, tuple) else (step, False)
        StageTransitionFactory(
            lead=lead,
            from_stage=previous,
            to_stage=stage,
            is_correction=correction,
            loss_reason=LossReason.COST if stage == Stage.LOST else None,
        )
        previous = stage
    loss_reason = LossReason.COST if previous == Stage.LOST else None
    Lead.objects.filter(pk=lead.pk).update(stage=previous, loss_reason=loss_reason)
    return lead


def reached(lead):
    row = with_reached(Lead.objects.filter(pk=lead.pk)).get()
    return row.applied, row.admitted


def test_straight_path_to_admitted():
    lead = history(
        Stage.NEW,
        Stage.CONTACTED,
        Stage.ENROLLED,
        Stage.EXAM,
        Stage.INTERVIEW,
        Stage.ADMITTED,
    )

    assert reached(lead) == (True, True)


def test_applied_then_lost_still_counts_as_applied():
    lead = history(Stage.NEW, Stage.CONTACTED, Stage.ENROLLED, Stage.LOST)

    assert reached(lead) == (True, False)


def test_move_to_enrolled_undone_by_a_correction_does_not_count():
    lead = history(Stage.NEW, Stage.CONTACTED, Stage.ENROLLED, (Stage.CONTACTED, True))

    assert reached(lead) == (False, False)


def test_later_move_undone_keeps_the_earlier_stage():
    lead = history(Stage.NEW, Stage.CONTACTED, Stage.ENROLLED, Stage.EXAM, (Stage.ENROLLED, True))

    assert reached(lead) == (True, False)


def test_correction_rows_themselves_never_count():
    """A correction back into an applied stage is not a new arrival there."""
    lead = history(Stage.NEW, Stage.CONTACTED, Stage.ENROLLED, Stage.EXAM, (Stage.ENROLLED, True))
    lead_only_correction = history(Stage.NEW, (Stage.ENROLLED, True))

    assert reached(lead) == (True, False)
    assert reached(lead_only_correction) == (False, False)


def test_creation_transition_only():
    lead = history(Stage.NEW)

    assert reached(lead) == (False, False)


def test_lead_without_transitions():
    lead = LeadFactory()

    assert reached(lead) == (False, False)


def test_one_query_for_many_leads():
    for _ in range(20):
        history(Stage.NEW, Stage.CONTACTED, Stage.ENROLLED)

    with CaptureQueriesContext(connection) as queries:
        rows = list(with_reached(Lead.objects.all()))

    assert len(queries) == 1
    assert all(row.applied for row in rows)
