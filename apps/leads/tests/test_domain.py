"""The funnel state machine (data-model.md, R7)."""

from itertools import product

import pytest

from apps.leads.domain import TRANSITIONS, Stage

EXPECTED = {
    "new": {"contacted", "lost"},
    "contacted": {"follow_up", "enrolled", "lost"},
    "follow_up": {"enrolled", "lost"},
    "enrolled": {"exam", "lost"},
    "exam": {"interview", "lost"},
    "interview": {"admitted", "lost"},
    "admitted": set(),
    "lost": {"follow_up"},
}


@pytest.mark.parametrize(("source", "target"), list(product(Stage, Stage)))
def test_a_move_is_allowed_if_and_only_if_it_is_listed(source, target):
    assert (target in TRANSITIONS[source]) == (target.value in EXPECTED[source.value])


def test_every_stage_has_an_entry():
    assert set(TRANSITIONS) == set(Stage)
