"""Funnel vocabulary and state machine (data-model.md). Stored values are the API codes."""

from django.db import models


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


class CreatedVia(models.TextChoices):
    WEB_FORM = "web_form", "Formulario web"
    STAFF = "staff", "Personal UPG"
    IMPORT = "import", "Importación"


CLOSED_STAGES = frozenset({Stage.ADMITTED, Stage.LOST})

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
