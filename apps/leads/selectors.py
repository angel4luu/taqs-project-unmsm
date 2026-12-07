"""Read queries over prospects and leads."""

from django.db.models import BooleanField, F, Prefetch, QuerySet, Window
from django.db.models.expressions import RawSQL
from django.db.models.functions import RowNumber
from django.http import Http404

from apps.catalog.models import AdmissionCycle, Program
from apps.leads.domain import CLOSED_STAGES, Stage
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition


def find_prospect_by_email(email_normalized: str | None) -> Prospect | None:
    if not email_normalized:
        return None
    return Prospect.objects.filter(email_normalized=email_normalized).first()


def find_prospect_by_phone(phone_e164: str | None) -> Prospect | None:
    if not phone_e164:
        return None
    return Prospect.objects.filter(phone_e164=phone_e164).first()


def find_open_lead(
    prospect: Prospect, program: Program | None, cycle: AdmissionCycle
) -> Lead | None:
    """The open lead for this prospect, program (None is "Por definir") and cycle."""
    return (
        Lead.objects.filter(prospect=prospect, program=program, cycle=cycle)
        .exclude(stage__in=CLOSED_STAGES)
        .first()
    )


def _with_history(leads: QuerySet[Lead]) -> QuerySet[Lead]:
    """Prospect and program in the same query, notes and transitions newest first: 3 in all."""
    # `ordinal` numbers a lead's notes from 1 (oldest) so that the API can give each one an id
    # that is unique within its lead, without exposing the UUID key.
    ordinal = Window(
        RowNumber(), partition_by=F("lead_id"), order_by=[F("created_at").asc(), F("id").asc()]
    )
    notes = FollowUpNote.objects.annotate(ordinal=ordinal).order_by("-created_at", "-id")
    transitions = StageTransition.objects.order_by("-created_at", "-id")
    return leads.select_related("prospect", "program").prefetch_related(
        Prefetch("notes", notes), Prefetch("transitions", transitions)
    )


def leads_for_cycle(cycle_code: str | None = None) -> QuerySet[Lead]:
    """The leads of a cycle (the current one by default), newest first."""
    if cycle_code:
        leads = Lead.objects.filter(cycle__code=cycle_code)
    else:
        leads = Lead.objects.filter(cycle__is_current=True)
    return _with_history(leads).order_by("-created_at", "-id")


def get_lead(public_id: str) -> Lead:
    """One lead with its history. Raises `Http404` (mapped to 404 `not_found`) if unknown."""
    lead = _with_history(Lead.objects.filter(public_id=public_id)).first()
    if lead is None:
        raise Http404
    return lead


# Funnel order after enrolment: reaching a later stage implies reaching the earlier ones.
APPLIED_STAGES = (Stage.ENROLLED, Stage.EXAM, Stage.INTERVIEW, Stage.ADMITTED)

# A non-correction transition into one of the stages that the lead's next transition does not
# undo (domain-model §8, research R6). A correction is the new transition back, flagged; the
# undone transition itself is not flagged, hence the look-ahead with LEAD().
_REACHED_SQL = f"""
EXISTS (
    SELECT 1 FROM (
        SELECT t.to_stage, t.is_correction,
               LEAD(t.is_correction) OVER (ORDER BY t.created_at) AS next_is_correction
        FROM {StageTransition._meta.db_table} t
        WHERE t.lead_id = {Lead._meta.db_table}.id
    ) s
    WHERE NOT s.is_correction AND s.next_is_correction IS NOT TRUE AND s.to_stage = ANY(%s)
)
"""


def _reached(stages) -> RawSQL:
    return RawSQL(_REACHED_SQL, ([str(s) for s in stages],), output_field=BooleanField())


def with_reached(leads: QuerySet[Lead]) -> QuerySet[Lead]:
    """Annotates `applied` (reached enrolled or later) and `admitted`, corrections excluded."""
    return leads.annotate(applied=_reached(APPLIED_STAGES), admitted=_reached([Stage.ADMITTED]))
