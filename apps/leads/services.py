"""Writes and business rules for prospects and leads. Views, commands and the admin call these."""

import datetime
from collections.abc import Mapping
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from apps.catalog.models import AdmissionCycle, Program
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
from apps.leads.signals import lead_registered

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
        update_fields = ["last_activity_at", "possible_duplicate", "updated_at"]
        if source == ConsentSource.WEB_FORM and open_lead.confirmation_sent_at is None:
            open_lead.confirmation_requested_at = timezone.now()
            update_fields.append("confirmation_requested_at")
        # Only these fields, so a concurrent stage change is never overwritten.
        open_lead.save(update_fields=update_fields)
        result = RegistrationResult(open_lead, created=False)

    if prospect.promo_opt_in != promo_opt_in:
        # Consent data is never overwritten from a registration; staff see the difference.
        _add_system_note(result.lead, OPT_IN_DIFFERS.format(answer="sí" if promo_opt_in else "no"))
    lead_registered.send(sender=Lead, lead=result.lead, created=result.created, source=source)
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
        "confirmation_requested_at": (timezone.now() if source == ConsentSource.WEB_FORM else None),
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


@transaction.atomic
def backdate_lead(public_id: str, created_at, first_response: datetime.timedelta) -> Lead:
    """Spread a newly seeded demo lead's history over a realistic past interval."""
    if not settings.DEMO_DATA_ALLOWED:
        raise ValidationError("El cambio de fechas solo está permitido para datos de prueba.")
    lead = _lock_lead(public_id)
    now = timezone.now()
    if now - lead.created_at > datetime.timedelta(hours=1):
        raise ValidationError("Solo se puede ajustar un interés recién creado.")
    if (
        timezone.is_naive(created_at)
        or created_at >= lead.created_at
        or not isinstance(first_response, datetime.timedelta)
        or first_response <= datetime.timedelta(0)
        or created_at + first_response >= now
    ):
        raise ValidationError("Las fechas de prueba deben estar en orden y antes de hoy.")

    transitions = list(lead.transitions.order_by("created_at", "pk"))
    notes = list(lead.notes.order_by("created_at", "pk"))
    events = sorted(
        [(item.created_at, "transition", item) for item in transitions]
        + [(item.created_at, "note", item) for item in notes],
        key=lambda row: (row[0], 0 if row[1] == "transition" else 1, str(row[2].pk)),
    )
    contact_index = next(
        (
            index
            for index, (_, kind, item) in enumerate(events)
            if (kind == "transition" and item.from_stage == Stage.NEW)
            or (kind == "note" and item.kind in CONTACT_NOTE_KINDS and not item.is_system)
        ),
        None,
    )
    if contact_index is not None:
        after_count = len(events) - contact_index - 1
        after_step = min(
            datetime.timedelta(minutes=1),
            (now - created_at - first_response) / (after_count + 1),
        )
    else:
        after_step = min(datetime.timedelta(hours=1), (now - created_at) / (len(events) + 1))

    moved = []
    for index, (_, kind, item) in enumerate(events):
        if index == 0:
            at = created_at
        elif contact_index is None:
            at = created_at + after_step * index
        elif index <= contact_index:
            at = created_at + first_response * index / contact_index
        else:
            at = created_at + first_response + after_step * (index - contact_index)
        model = StageTransition if kind == "transition" else FollowUpNote
        model.objects.filter(pk=item.pk).update(created_at=at)
        moved.append(at)

    Lead.objects.filter(pk=lead.pk).update(
        created_at=created_at,
        # A web request moves with the creation, so seeding leaves no confirmation to retry.
        confirmation_requested_at=created_at if lead.confirmation_requested_at else None,
        first_contacted_at=(created_at + first_response) if contact_index is not None else None,
        last_activity_at=max(moved, default=created_at),
    )
    lead.refresh_from_db()
    return lead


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


# --- Historical leads (feature 002, research R7; reused by feature 004's Excel import) ---

HISTORY_BAD_PATH = "Historial {n}: la secuencia de etapas no está permitida."
HISTORY_BAD_REASON = (
    "Historial {n}: el motivo de no conversión solo va (y es obligatorio) en No convertido."
)
HISTORY_BAD_DATES = (
    "Historial {n}: las fechas deben ser crecientes y no anteriores a la fecha de registro."
)
HISTORY_NO_CONSENT = "Historial {n}: falta el consentimiento."
HISTORY_NO_CONTACT = "Historial {n}: falta un correo o un celular de contacto."
HISTORY_BAD_PROGRAM = "Historial {n}: el programa no existe."


@dataclass
class HistoricalTransition:
    to_stage: str
    at: datetime.datetime
    loss_reason: str | None = None


@dataclass
class HistoricalNote:
    kind: str
    at: datetime.datetime
    body: str


@dataclass
class HistoricalLead:
    """One prospect with one lead and its whole history, with the real dates."""

    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    consent_at: datetime.datetime | None
    consent_text_version: str
    consent_source: str
    promo_opt_in: bool
    program_code: str | None
    cycle: AdmissionCycle
    channel: str
    preferred_contact: str
    message: str
    created_via: str
    created_at: datetime.datetime
    first_contacted_at: datetime.datetime | None
    transitions: list[HistoricalTransition]
    notes: list[HistoricalNote]


def _strictly_increasing(start: datetime.datetime, times: list[datetime.datetime]) -> bool:
    previous = None
    for when in times:
        if when < start or (previous is not None and when <= previous):
            return False
        previous = when
    return True


def _validate_history(n: int, record: HistoricalLead) -> None:
    path = record.transitions
    if not path or path[0].to_stage != Stage.NEW:
        raise ValidationError(HISTORY_BAD_PATH.format(n=n))
    for before, after in zip(path, path[1:], strict=False):
        if after.to_stage not in TRANSITIONS[Stage(before.to_stage)]:
            raise ValidationError(HISTORY_BAD_PATH.format(n=n))
    for step in path:
        lost = step.to_stage == Stage.LOST
        if lost != (step.loss_reason is not None) or (
            lost and step.loss_reason not in LossReason.values
        ):
            raise ValidationError(HISTORY_BAD_REASON.format(n=n))
    start = record.created_at
    first_ok = record.first_contacted_at is None or record.first_contacted_at >= start
    if not (
        first_ok
        and _strictly_increasing(start, [t.at for t in path])
        and _strictly_increasing(start, [note.at for note in record.notes])
    ):
        raise ValidationError(HISTORY_BAD_DATES.format(n=n))
    if record.consent_at is None or not record.consent_text_version:
        raise ValidationError(HISTORY_NO_CONSENT.format(n=n))
    if not record.email and not record.phone:
        raise ValidationError(HISTORY_NO_CONTACT.format(n=n))


def _unique_public_ids(count: int) -> list[str]:
    ids: set[str] = set()
    while len(ids) < count:
        candidates = {generate_public_id() for _ in range(count - len(ids))} - ids
        taken = set(
            Lead.objects.filter(public_id__in=candidates).values_list("public_id", flat=True)
        )
        ids |= candidates - taken
    return list(ids)


@transaction.atomic
def insert_historical_leads(records: list[HistoricalLead]) -> list[Lead]:
    """Inserts past leads with their real dates, all or nothing (research R7).

    Every record is validated with the funnel rules first (allowed moves in order, loss reason
    only on No convertido, consent, a contact, increasing dates), so no impossible history is
    stored. `created_at` is `auto_now_add`, so the real dates are set right after the insert,
    in the same transaction and only on the rows inserted here: rows that existed before are
    never touched, and no stored history is ever changed.
    """
    for n, record in enumerate(records, start=1):
        _validate_history(n, record)
    codes = {r.program_code for r in records if r.program_code}
    programs = {p.code: p for p in Program.objects.filter(code__in=codes)}
    for n, record in enumerate(records, start=1):
        if record.program_code and record.program_code not in programs:
            raise ValidationError(HISTORY_BAD_PROGRAM.format(n=n))

    prospects = Prospect.objects.bulk_create(
        Prospect(
            first_name=r.first_name,
            last_name=r.last_name,
            email_normalized=r.email,
            phone_e164=r.phone,
            consent_at=r.consent_at,
            consent_text_version=r.consent_text_version,
            consent_source=r.consent_source,
            promo_opt_in=r.promo_opt_in,
        )
        for r in records
    )
    leads = Lead.objects.bulk_create(
        Lead(
            public_id=public_id,
            prospect=prospect,
            program=programs.get(r.program_code),
            cycle=r.cycle,
            stage=r.transitions[-1].to_stage,
            loss_reason=r.transitions[-1].loss_reason,
            channel=r.channel,
            preferred_contact=r.preferred_contact,
            message=r.message,
            created_via=r.created_via,
            first_contacted_at=r.first_contacted_at,
            last_activity_at=max([r.created_at, *(t.at for t in r.transitions)]
                                 + [note.at for note in r.notes]),
        )
        for r, prospect, public_id in zip(
            records, prospects, _unique_public_ids(len(records)), strict=True
        )
    )  # fmt: skip
    transitions, notes = [], []
    for r, lead in zip(records, leads, strict=True):
        label = CreatedVia(r.created_via).label
        previous = None
        for step in r.transitions:
            transitions.append(
                StageTransition(
                    lead=lead,
                    from_stage=previous,
                    to_stage=step.to_stage,
                    loss_reason=step.loss_reason,
                    actor_label=label,
                )
            )
            previous = step.to_stage
        notes += [
            FollowUpNote(lead=lead, kind=note.kind, body=note.body, author_label=label)
            for note in r.notes
        ]
    StageTransition.objects.bulk_create(transitions)
    FollowUpNote.objects.bulk_create(notes)

    # The real dates, on the rows inserted above only.
    for prospect, r in zip(prospects, records, strict=True):
        prospect.created_at = r.created_at
    for lead, r in zip(leads, records, strict=True):
        lead.created_at = r.created_at
    times = iter(t.at for r in records for t in r.transitions)
    for transition in transitions:
        transition.created_at = next(times)
    note_times = iter(note.at for r in records for note in r.notes)
    for note in notes:
        note.created_at = next(note_times)
    for model, rows in (
        (Prospect, prospects),
        (Lead, leads),
        (StageTransition, transitions),
        (FollowUpNote, notes),
    ):
        model.objects.bulk_update(rows, ["created_at"], batch_size=1000)  # fmt: skip
    return leads
