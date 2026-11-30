"""Read queries over prospects and leads."""

from apps.catalog.models import AdmissionCycle, Program
from apps.leads.domain import CLOSED_STAGES
from apps.leads.models import Lead, Prospect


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
