"""Writes and business rules for prospects and leads. Views, commands and the admin call these."""

from collections.abc import Mapping
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from apps.catalog.models import Program
from apps.catalog.selectors import get_active_program, get_current_cycle
from apps.core.exceptions import InvalidTransition
from apps.leads.domain import (
    CLOSED_STAGES,
    CONSENT_REQUIRED,
    CONTACT_NOTE_KINDS,
    INVALID_LOSS_REASON,
    INVALID_NOTE_KIND,
    INVALID_PROGRAM,
    INVALID_STAGE,
    LOSS_REASON_REQUIRED,
    NOTE_BODY_MAX_LENGTH,
    NOTE_BODY_REQUIRED,
    NOTE_BODY_TOO_LONG,
    ORIENTATION,
    TRANSITIONS,
    Channel,
    ConsentSource,
    ContactMethod,
    CreatedVia,
    LossReason,
    NoteKind,
    Stage,
    generate_public_id,
)
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition
from apps.leads.normalization import normalize_email, normalize_phone
from apps.leads.selectors import find_open_lead, find_prospect_by_email, find_prospect_by_phone

# A violation of one of these means a concurrent request stored the same person or lead first.
DEDUP_CONSTRAINTS = {
    "leads_prospect_email_unique",
    "leads_prospect_phone_unique",
    "leads_lead_one_open",
}
PUBLIC_ID_RETRIES = 5

CONTACT_REQUIRED = "Indica un correo o un celular."
SYSTEM_AUTHOR = "Sistema"
REREGISTERED = {
    ConsentSource.WEB_FORM: "Se volvió a registrar vía formulario web",
    ConsentSource.STAFF: "Se volvió a registrar vía registro manual",
}
OPT_IN_DIFFERS = (
    "En un nuevo registro se indicó «acepta promociones: {answer}». "
    "El valor guardado no se modificó."
)


@dataclass(frozen=True)
class RegistrationResult:
    lead: Lead
    # False when an open lead already existed.
    created: bool


@transaction.atomic
def register_lead(data: Mapping, *, source: str, actor=None) -> RegistrationResult:
    """Records a prospect's interest in a program for the current cycle (R6, R11).

    `data` holds the registration fields of the API contract. `source` is a `ConsentSource`,
    and `actor` the staff member registering by hand.
    """
    if data.get("consent") is not True:
        raise ValidationError({"consent": CONSENT_REQUIRED})
    try:
        with transaction.atomic():
            return _register(data, source, actor)
    except IntegrityError as error:
        if _violated_constraint(error) not in DEDUP_CONSTRAINTS:
            raise
    # The savepoint is rolled back, and the concurrent rows are now visible: look again, once.
    return _register(data, source, actor)


def _register(data: Mapping, source: str, actor) -> RegistrationResult:
    email = normalize_email(data.get("email"))
    phone = normalize_phone(data.get("phone"))
    if not email and not phone:
        raise ValidationError(CONTACT_REQUIRED)
    program = _resolve_program(data.get("program"))
    cycle = get_current_cycle()
    promo_opt_in = bool(data.get("promo_opt_in"))

    by_email = find_prospect_by_email(email)
    by_phone = find_prospect_by_phone(phone)
    prospect = by_email or by_phone
    # The email belongs to one person and the phone to another: keep the email match and flag it.
    split_match = bool(by_email and by_phone and by_email != by_phone)

    if prospect is None:
        prospect = Prospect.objects.create(
            first_name=data["first_name"].strip(),
            last_name=data["last_name"].strip(),
            email_normalized=email,
            phone_e164=phone,
            consent_at=timezone.now(),
            consent_text_version=settings.CONSENT_TEXT_VERSION,
            consent_source=source,
            promo_opt_in=promo_opt_in,
        )
        open_lead = None
    else:
        _fill_empty_fields(
            prospect,
            first_name=data["first_name"].strip(),
            last_name=data["last_name"].strip(),
            # A contact that already belongs to someone else is never copied.
            email_normalized=None if by_email else email,
            phone_e164=None if by_phone else phone,
        )
        open_lead = find_open_lead(prospect, program, cycle)

    if open_lead is None:
        lead = _create_lead(data, prospect, program, cycle, source, actor, split_match)
        result = RegistrationResult(lead, created=True)
    else:
        _add_system_note(open_lead, REREGISTERED[source])
        open_lead.last_activity_at = timezone.now()
        open_lead.possible_duplicate = open_lead.possible_duplicate or split_match
        # Only these fields, so a concurrent stage change is never overwritten.
        open_lead.save(update_fields=["last_activity_at", "possible_duplicate", "updated_at"])
        result = RegistrationResult(open_lead, created=False)

    if prospect.promo_opt_in != promo_opt_in:
        # Consent data is never overwritten from a registration; staff see the difference.
        _add_system_note(result.lead, OPT_IN_DIFFERS.format(answer="sí" if promo_opt_in else "no"))
    return result


def _resolve_program(code) -> Program | None:
    if code == ORIENTATION:
        return None
    program = get_active_program(code) if code else None
    if program is None:
        raise ValidationError({"program": INVALID_PROGRAM})
    return program


def _fill_empty_fields(prospect: Prospect, **values) -> None:
    filled = [name for name, value in values.items() if value and not getattr(prospect, name)]
    if not filled:
        return
    for name in filled:
        setattr(prospect, name, values[name])
    prospect.save(update_fields=[*filled, "updated_at"])


def _create_lead(data, prospect, program, cycle, source, actor, possible_duplicate) -> Lead:
    fields = {
        "prospect": prospect,
        "program": program,
        "cycle": cycle,
        "channel": data.get("channel") or Channel.WEB,
        "preferred_contact": data.get("preferred_contact") or ContactMethod.WHATSAPP,
        "message": data.get("message") or "",
        "utm_source": data.get("utm_source") or "",
        "utm_medium": data.get("utm_medium") or "",
        "utm_campaign": data.get("utm_campaign") or "",
        "created_via": CreatedVia(source),
        "created_by": actor,
        "last_activity_at": timezone.now(),
        "possible_duplicate": possible_duplicate,
    }
    lead = _insert_with_public_id(fields)
    StageTransition.objects.create(
        lead=lead,
        from_stage=None,
        to_stage=Stage.NEW,
        actor=actor,
        actor_label=actor.display_name if actor else CreatedVia(source).label,
    )
    return lead


def _insert_with_public_id(fields: dict) -> Lead:
    for retries_left in range(PUBLIC_ID_RETRIES, -1, -1):
        try:
            with transaction.atomic():
                return Lead.objects.create(public_id=generate_public_id(), **fields)
        except IntegrityError as error:
            collided = "public_id" in _violated_constraint(error)
            if not collided or not retries_left:
                raise


def _violated_constraint(error: IntegrityError) -> str:
    diagnostics = getattr(error.__cause__, "diag", None)
    return getattr(diagnostics, "constraint_name", None) or ""


def _add_system_note(lead: Lead, body: str) -> FollowUpNote:
    """An automatic entry in the follow-up log. It never counts as a contact."""
    return _append_note(lead, NoteKind.NOTE, body, author=None, is_system=True)


def _append_note(lead: Lead, kind: str, body: str, *, author, is_system=False) -> FollowUpNote:
    """The one way a row enters the follow-up log. The caller updates the lead."""
    return FollowUpNote.objects.create(
        lead=lead,
        kind=kind,
        is_system=is_system,
        body=body,
        author=author,
        author_label=author.display_name if author else SYSTEM_AUTHOR,
    )


def _lock_lead(public_id: str) -> Lead:
    """The lead row, locked until the transaction ends. Raises `Http404` if unknown."""
    lead = Lead.objects.select_for_update().filter(public_id=public_id).first()
    if lead is None:
        raise Http404
    return lead


@transaction.atomic
def add_note(public_id: str, kind: str, body: str, *, actor) -> Lead:
    """Appends a staff note to a lead's follow-up log (R10).

    A contact note (WhatsApp, call or email) on a lead never contacted before sets
    `first_contacted_at`; an internal note does not.
    """
    lead = _lock_lead(public_id)
    if kind not in NoteKind.values:
        raise ValidationError({"kind": INVALID_NOTE_KIND})
    text = (body or "").strip()
    if not text:
        raise ValidationError({"body": NOTE_BODY_REQUIRED})
    if len(text) > NOTE_BODY_MAX_LENGTH:
        raise ValidationError({"body": NOTE_BODY_TOO_LONG})

    note = _append_note(lead, kind, text, author=actor)
    lead.last_activity_at = note.created_at
    update_fields = ["last_activity_at", "updated_at"]
    if kind in CONTACT_NOTE_KINDS and lead.first_contacted_at is None:
        lead.first_contacted_at = note.created_at
        update_fields.append("first_contacted_at")
    lead.save(update_fields=update_fields)
    return lead


@transaction.atomic
def set_follow_up(public_id: str, when, *, actor) -> Lead:
    """Sets, changes or clears (`None`) the next follow-up date. Nothing else changes.

    A past date is kept: the portal shows the lead as overdue. `actor` is kept for symmetry with
    the other staff services and for a future audit entry.
    """
    lead = _lock_lead(public_id)
    lead.follow_up_at = when
    lead.save(update_fields=["follow_up_at", "updated_at"])
    return lead


@transaction.atomic
def change_stage(public_id: str, to_stage: str, *, actor, loss_reason: str | None = None) -> Lead:
    """Moves a lead in the funnel. The only code that may change `Lead.stage` (R7).

    The row is locked, so concurrent moves run one after the other and each is checked against
    the result of the previous one.
    """
    lead = _lock_lead(public_id)
    if to_stage not in Stage.values:
        raise ValidationError({"stage": INVALID_STAGE})
    current, target = Stage(lead.stage), Stage(to_stage)
    if target not in TRANSITIONS[current]:
        raise InvalidTransition(f"No se puede mover de «{current.label}» a «{target.label}».")

    reason = loss_reason or None
    if target == Stage.LOST:
        if reason is None:
            raise ValidationError({"loss_reason": LOSS_REASON_REQUIRED})
        if reason not in LossReason.values:
            raise ValidationError({"loss_reason": INVALID_LOSS_REASON})
    else:
        reason = None

    now = timezone.now()
    if current == Stage.NEW and lead.first_contacted_at is None:
        lead.first_contacted_at = now
    if target in CLOSED_STAGES:
        lead.follow_up_at = None
    lead.stage = target
    lead.loss_reason = reason
    lead.last_activity_at = now
    lead.save()
    StageTransition.objects.create(
        lead=lead,
        from_stage=current,
        to_stage=target,
        loss_reason=reason,
        actor=actor,
        actor_label=actor.display_name,
    )
    return lead
