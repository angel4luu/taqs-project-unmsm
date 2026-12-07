"""Notification delivery services."""

import logging
from dataclasses import dataclass
from datetime import timedelta
from smtplib import SMTPException
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.leads.domain import CLOSED_STAGES, ConsentSource, ContactMethod, CreatedVia, Stage
from apps.leads.models import Lead
from apps.notifications.email import Outcome, is_allowed, is_deliverable, send_email
from apps.notifications.models import DigestDelivery
from apps.notifications.selectors import (
    confirmation_candidates,
    digest_leads,
    digest_recipients,
)

logger = logging.getLogger("apps.notifications")


@dataclass(frozen=True)
class ConfirmationCounts:
    pending: int = 0
    sent: int = 0
    captured: int = 0
    undeliverable: int = 0
    skipped: int = 0
    failed: int = 0


def _confirmation_context(lead):
    return {
        "first_name": lead.prospect.first_name,
        "public_id": lead.public_id,
        "program_name": lead.program.name if lead.program else None,
        "brochure_url": lead.program.brochure_url if lead.program else None,
        "contact_label": {
            ContactMethod.WHATSAPP: "WhatsApp",
            ContactMethod.EMAIL: "correo",
            ContactMethod.PHONE: "llamada",
        }.get(lead.preferred_contact, "WhatsApp"),
        "contact": {
            "email": settings.UPG_CONTACT_EMAIL,
            "whatsapp": settings.UPG_CONTACT_WHATSAPP,
            "hours": settings.UPG_CONTACT_HOURS,
        },
        "privacy_url": f"{settings.PORTAL_BASE_URL}/privacidad/",
    }


def send_confirmation(lead_id, source, now=None) -> Outcome | None:
    """Sends a lead's confirmation once. `None` means the send failed and stays pending."""
    if source != ConsentSource.WEB_FORM:
        return Outcome.SKIPPED
    now = now or timezone.now()
    public_id = None
    try:
        with transaction.atomic():
            lead = (
                Lead.objects.select_related("prospect", "program")
                .select_for_update(skip_locked=True, of=("self",))
                .filter(pk=lead_id)
                .first()
            )
            if lead is None:
                return Outcome.SKIPPED
            public_id = lead.public_id
            if (
                lead.confirmation_sent_at is not None
                or lead.confirmation_requested_at is None
                or lead.created_via in (CreatedVia.SYNTHETIC, CreatedVia.IMPORT)
            ):
                return Outcome.SKIPPED
            result = send_email(
                "confirmation",
                lead.prospect.email_normalized,
                _confirmation_context(lead),
                ref=lead.public_id,
            )
            if result in (Outcome.SENT, Outcome.CAPTURED):
                lead.confirmation_sent_at = now
                lead.save(update_fields=["confirmation_sent_at", "updated_at"])
                logger.info("confirmation sent", extra={"lead": lead.public_id})
            return result
    except (SMTPException, OSError, TimeoutError) as error:
        logger.warning(
            "confirmation failed",
            extra={"lead": public_id, "error": type(error).__name__},
        )
        return None


def retry_confirmations(now, dry_run=False) -> ConfirmationCounts:
    candidates = list(confirmation_candidates(now))
    counts = dict.fromkeys(("sent", "captured", "undeliverable", "skipped", "failed"), 0)
    counts["pending"] = len(candidates)
    for lead in candidates:
        if dry_run:
            if not is_deliverable(lead.prospect.email_normalized):
                result = Outcome.UNDELIVERABLE
            elif not is_allowed(lead.prospect.email_normalized):
                result = Outcome.CAPTURED
            else:
                result = Outcome.SENT
        else:
            result = send_confirmation(lead.pk, ConsentSource.WEB_FORM, now)
        if result is None:
            counts["failed"] += 1
        else:
            counts[result.value] += 1
    return ConfirmationCounts(**counts)


@dataclass(frozen=True)
class DigestCounts:
    recipients: int = 0
    sent: int = 0
    already_sent: int = 0
    captured: int = 0
    failed: int = 0
    due: bool = False


def digest_sections(leads, now):
    today = timezone.localtime(now, ZoneInfo("America/Lima")).date()
    tomorrow = today + timedelta(days=1)
    sections = {"unattended": [], "follow_up": [], "inactive": []}
    for lead in leads:
        if lead.stage in CLOSED_STAGES:
            continue
        if lead.stage == Stage.NEW and lead.created_at < now - timedelta(
            hours=settings.DIGEST_UNATTENDED_HOURS
        ):
            sections["unattended"].append(lead)
        elif (
            lead.follow_up_at
            and timezone.localtime(lead.follow_up_at, ZoneInfo("America/Lima")).date() < tomorrow
        ):
            sections["follow_up"].append(lead)
        elif lead.last_activity_at < now - timedelta(days=settings.DIGEST_INACTIVE_DAYS):
            sections["inactive"].append(lead)
    sections["unattended"].sort(key=lambda item: (item.created_at, item.pk))
    sections["follow_up"].sort(key=lambda item: (item.follow_up_at, item.pk))
    sections["inactive"].sort(key=lambda item: (item.last_activity_at, item.pk))
    return sections


_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _date_label(day):
    return f"{_WEEKDAYS[day.weekday()]} {day.day} de {_MONTHS[day.month - 1]}"


def _recipient_context(user, leads, now):
    local_now = timezone.localtime(now, ZoneInfo("America/Lima"))
    sections = digest_sections(leads, now)
    ordered = []
    for key, title in (
        ("unattended", "Sin atender"),
        ("follow_up", "Seguimientos para hoy o vencidos"),
        ("inactive", "Sin actividad"),
    ):
        rows = []
        for lead in sections[key]:
            if key == "unattended":
                days = (now - lead.created_at).days
                waiting = f"registrado hace {days} días"
            elif key == "follow_up":
                follow_day = timezone.localtime(lead.follow_up_at, local_now.tzinfo).date()
                days = (local_now.date() - follow_day).days
                status = "hoy" if days == 0 else f"vencido hace {days} días"
                short_month = _MONTHS[follow_day.month - 1][:3]
                waiting = f"programado para el {follow_day.day:02d}-{short_month} ({status})"
            else:
                days = (now - lead.last_activity_at).days
                waiting = f"sin actividad hace {days} días"
            rows.append(
                {
                    "name": f"{lead.prospect.first_name} {lead.prospect.last_name}",
                    "program": lead.program.short_name
                    if lead.program
                    else "Por definir (orientación)",
                    "stage": lead.get_stage_display(),
                    "waiting": waiting,
                    "url": f"{settings.PORTAL_BASE_URL}/portal/interesado/?id={lead.public_id}",
                }
            )
        if rows:
            ordered.append({"title": title, "rows": rows})
    return {
        "date_label": _date_label(local_now.date()),
        "display_name": user.display_name,
        "total": sum(len(value) for value in sections.values()),
        "n_unattended": len(sections["unattended"]),
        "n_follow_up": len(sections["follow_up"]),
        "n_inactive": len(sections["inactive"]),
        "sections": ordered,
        "portal_url": f"{settings.PORTAL_BASE_URL}/portal/",
    }


def _digest_due(now):
    local_now = timezone.localtime(now, ZoneInfo("America/Lima"))
    first, last = (int(value) for value in settings.DIGEST_WEEKDAYS.split("-", 1))
    hour, minute = (int(value) for value in settings.DIGEST_SEND_AFTER.split(":", 1))
    return first <= local_now.weekday() <= last and (local_now.hour, local_now.minute) >= (
        hour,
        minute,
    )


def send_digests(now, force=False, dry_run=False) -> DigestCounts:
    due = force or _digest_due(now)
    if not due:
        return DigestCounts(due=False)
    recipients = digest_recipients(digest_leads(now))
    if not recipients:
        logger.warning("digest skipped: no recipients")
        return DigestCounts(due=True)
    counts = {
        "recipients": len(recipients),
        "sent": 0,
        "already_sent": 0,
        "captured": 0,
        "failed": 0,
        "due": True,
    }
    day = timezone.localtime(now, ZoneInfo("America/Lima")).date()
    for user, leads in recipients.items():
        if dry_run:
            existing = DigestDelivery.objects.filter(recipient=user, day=day).first()
            if existing and existing.sent_at:
                counts["already_sent"] += 1
            elif is_allowed(user.email):
                counts["sent"] += 1
            else:
                counts["captured"] += 1
            continue
        marker, _ = DigestDelivery.objects.get_or_create(recipient=user, day=day)
        try:
            with transaction.atomic():
                locked = (
                    DigestDelivery.objects.select_for_update(skip_locked=True)
                    .filter(pk=marker.pk)
                    .first()
                )
                if locked is None:
                    continue
                if locked.sent_at is not None:
                    counts["already_sent"] += 1
                    continue
                context = _recipient_context(user, leads, now)
                outcome = send_email("digest", user.email, context, ref=f"user:{user.pk}")
                if outcome in (Outcome.SENT, Outcome.CAPTURED):
                    locked.sent_at = now
                    locked.save(update_fields=["sent_at"])
                    counts["sent" if outcome == Outcome.SENT else "captured"] += 1
                    logger.info(
                        "digest sent",
                        extra={
                            "recipient": str(user.pk),
                            "unattended": context["n_unattended"],
                            "follow_up": context["n_follow_up"],
                            "inactive": context["n_inactive"],
                        },
                    )
                else:
                    counts["failed"] += 1
        except Exception as error:
            logger.warning(
                "digest failed",
                extra={"recipient": str(user.pk), "error": type(error).__name__},
            )
            counts["failed"] += 1
    return DigestCounts(**counts)
