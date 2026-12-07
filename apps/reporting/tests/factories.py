"""Helpers to build lead histories with chosen dates for report tests."""

import datetime as dt

from apps.leads.domain import CreatedVia, LossReason, Stage
from apps.leads.models import Lead, StageTransition
from apps.leads.tests.factories import LeadFactory, StageTransitionFactory

PATHS = {
    Stage.NEW: [Stage.NEW],
    Stage.CONTACTED: [Stage.NEW, Stage.CONTACTED],
    Stage.ENROLLED: [Stage.NEW, Stage.CONTACTED, Stage.ENROLLED],
    Stage.ADMITTED: [
        Stage.NEW, Stage.CONTACTED, Stage.ENROLLED, Stage.EXAM, Stage.INTERVIEW, Stage.ADMITTED,
    ],
    Stage.LOST: [Stage.NEW, Stage.CONTACTED, Stage.LOST],
}  # fmt: skip


def lead_in(cycle, stage=Stage.NEW, created=None, first_contact_hours=None, synthetic=False):
    """A lead of `cycle` that followed the usual path to `stage`, created at `created`."""
    created = created or dt.datetime.combine(cycle.registration_opens, dt.time(12), tzinfo=dt.UTC)
    loss = {"loss_reason": LossReason.COST} if stage == Stage.LOST else {}
    via = CreatedVia.SYNTHETIC if synthetic else CreatedVia.WEB_FORM
    lead = LeadFactory(cycle=cycle, stage=stage, created_via=via, **loss)
    first = created + dt.timedelta(hours=first_contact_hours) if first_contact_hours else None
    Lead.objects.filter(pk=lead.pk).update(created_at=created, first_contacted_at=first)
    previous = None
    for to_stage in PATHS[stage]:
        StageTransitionFactory(
            lead=lead,
            from_stage=previous,
            to_stage=to_stage,
            loss_reason=LossReason.COST if to_stage == Stage.LOST else None,
        )
        previous = to_stage
    return lead


def correct_last_move(lead, back_to):
    """Appends a correction back to `back_to` (the previous transition is undone)."""
    last = lead.transitions.order_by("-created_at").first()
    StageTransition.objects.create(
        lead=lead, from_stage=last.to_stage, to_stage=back_to, actor_label="Prueba",
        is_correction=True,
    )  # fmt: skip
    Lead.objects.filter(pk=lead.pk).update(stage=back_to)
