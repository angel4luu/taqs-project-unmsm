"""Funnel vocabulary and state machine (data-model.md). Stored values are the API codes."""

import secrets

from django.db import models

# "Aún no lo decido": a program choice that is never stored. The lead has no program.
ORIENTATION = "orientacion"
INVALID_PROGRAM = "Elige un programa o la opción de orientación"
LOSS_REASON_REQUIRED = "Indica el motivo de no conversión"
INVALID_LOSS_REASON = "Motivo de no conversión no válido"
INVALID_STAGE = "Etapa no válida"
CONSENT_REQUIRED = "Debes aceptar el tratamiento de tus datos personales."
INVALID_NOTE_KIND = "Tipo de interacción no válido"
NOTE_BODY_REQUIRED = "Escribe el detalle de la interacción"
NOTE_BODY_MAX_LENGTH = 2000
NOTE_BODY_TOO_LONG = f"El texto no puede superar {NOTE_BODY_MAX_LENGTH} caracteres"

# Without the look-alikes 0/O, 1/I and L, so the code can be read over the phone (R5).
PUBLIC_ID_PREFIX = "PG-"
PUBLIC_ID_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
PUBLIC_ID_LENGTH = 6
PUBLIC_ID_PATTERN = r"^PG-[2-9A-HJKMNP-Z]{6}$"


def generate_public_id() -> str:
    """A random, non-sequential lead code such as `PG-7K3M9Q`. Uniqueness is the caller's job."""
    code = "".join(secrets.choice(PUBLIC_ID_ALPHABET) for _ in range(PUBLIC_ID_LENGTH))
    return PUBLIC_ID_PREFIX + code


class Stage(models.TextChoices):
    NEW = "new", "Nuevo"
    CONTACTED = "contacted", "Contactado"
    FOLLOW_UP = "follow_up", "En seguimiento"
    ENROLLED = "enrolled", "Inscrito"
    EXAM = "exam", "Examen"
    INTERVIEW = "interview", "Entrevista"
    ADMITTED = "admitted", "Admitido"
    LOST = "lost", "No convertido"


class Channel(models.TextChoices):
    FACEBOOK = "facebook", "Facebook"
    INSTAGRAM = "instagram", "Instagram"
    LINKEDIN = "linkedin", "LinkedIn"
    TIKTOK = "tiktok", "TikTok"
    WHATSAPP = "whatsapp", "WhatsApp"
    WEB = "web", "Web"
    REFERRAL = "referral", "Referido"


class ContactMethod(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Correo"
    PHONE = "phone", "Llamada"


class NoteKind(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    CALL = "call", "Llamada"
    EMAIL = "email", "Correo"
    NOTE = "note", "Nota interna"


class LossReason(models.TextChoices):
    COST = "cost", "Costo del programa"
    SCHEDULE = "schedule", "Horarios no compatibles"
    OTHER_UNIVERSITY = "other_university", "Eligió otra universidad"
    REQUIREMENTS = "requirements", "No cumple requisitos"
    POSTPONED = "postponed", "Postergó para otro proceso"
    UNRESPONSIVE = "unresponsive", "Dejó de responder"


class ConsentSource(models.TextChoices):
    WEB_FORM = "web_form", "Formulario web"
    STAFF = "staff", "Personal UPG"
    IMPORT = "import", "Importación"
    # Demo data only (feature 002, R7): synthetic past cycles, never a real prospect.
    SYNTHETIC = "synthetic", "Datos sintéticos (demo)"


class CreatedVia(models.TextChoices):
    WEB_FORM = "web_form", "Formulario web"
    STAFF = "staff", "Personal UPG"
    IMPORT = "import", "Importación"
    # Demo data only (feature 002, R7): synthetic past cycles, never a real prospect.
    SYNTHETIC = "synthetic", "Datos sintéticos (demo)"


CLOSED_STAGES = frozenset({Stage.ADMITTED, Stage.LOST})

# Notes that record a real exchange with the prospect; internal notes are not contacts (R10).
CONTACT_NOTE_KINDS = frozenset({NoteKind.WHATSAPP, NoteKind.CALL, NoteKind.EMAIL})

# Allowed moves. `lost → follow_up` reopens a lead; `admitted` is final.
TRANSITIONS: dict[Stage, frozenset[Stage]] = {
    Stage.NEW: frozenset({Stage.CONTACTED, Stage.LOST}),
    Stage.CONTACTED: frozenset({Stage.FOLLOW_UP, Stage.ENROLLED, Stage.LOST}),
    Stage.FOLLOW_UP: frozenset({Stage.ENROLLED, Stage.LOST}),
    Stage.ENROLLED: frozenset({Stage.EXAM, Stage.LOST}),
    Stage.EXAM: frozenset({Stage.INTERVIEW, Stage.LOST}),
    Stage.INTERVIEW: frozenset({Stage.ADMITTED, Stage.LOST}),
    Stage.ADMITTED: frozenset(),
    Stage.LOST: frozenset({Stage.FOLLOW_UP}),
}
