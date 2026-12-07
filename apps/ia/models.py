"""Admission facts, monthly assistant usage (006) and model versions (002). No transcript table."""

from django.conf import settings
from django.core.validators import MaxLengthValidator
from django.db import models
from django.db.models import Q

BODY_MAX_LENGTH = 2000


class Topic(models.TextChoices):
    REQUIREMENTS = "requirements", "Requisitos"
    MODALITY = "modality", "Modalidad y horarios"
    SCHEDULE = "schedule", "Cronograma"
    COST_POLICY = "cost_policy", "Política de costos"
    ADMISSION_STEPS = "admission_steps", "Pasos de admisión"
    OTHER = "other", "Otro"


class AdmissionFact(models.Model):
    """One concise public admission fact. Only active, approved facts reach the assistant."""

    topic = models.CharField("tema", max_length=20, choices=Topic.choices)
    title = models.CharField("título", max_length=120)
    body = models.TextField(
        "texto",
        max_length=BODY_MAX_LENGTH,
        blank=True,
        validators=[MaxLengthValidator(BODY_MAX_LENGTH)],
        help_text="Texto público aprobado. Sin datos personales ni montos no publicados.",
    )
    source_url = models.URLField("enlace de la fuente oficial", max_length=500)
    source_title = models.CharField("nombre de la fuente", max_length=200)
    source_checked_at = models.DateField("fuente revisada el")
    # NULL (not "") means "not cycle-specific"; the together-or-none constraint relies on it.
    cycle_code = models.CharField(  # noqa: DJ001
        "código del proceso",
        max_length=10,
        null=True,
        blank=True,
        help_text="Solo para un cronograma de un proceso específico, junto con ambas fechas.",
    )
    registration_opens = models.DateField("inicio de inscripciones", null=True, blank=True)
    registration_closes = models.DateField("cierre de inscripciones", null=True, blank=True)
    approved_at = models.DateTimeField("aprobado el", null=True, blank=True, editable=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="aprobado por",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
    )
    active = models.BooleanField("activo", default=True)
    created_at = models.DateTimeField("creado el", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado el", auto_now=True)

    class Meta:
        verbose_name = "dato de admisión"
        verbose_name_plural = "datos de admisión"
        ordering = ["topic", "title"]
        permissions = [("approve_admissionfact", "Can approve dato de admisión")]
        constraints = [
            models.CheckConstraint(
                condition=Q(approved_at__isnull=True) | ~Q(body=""),
                name="ia_fact_approved_body_not_empty",
                violation_error_message="Un dato aprobado debe tener texto.",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        cycle_code__isnull=True,
                        registration_opens__isnull=True,
                        registration_closes__isnull=True,
                    )
                    | Q(
                        topic="schedule",
                        cycle_code__isnull=False,
                        registration_opens__isnull=False,
                        registration_closes__isnull=False,
                    )
                ),
                name="ia_fact_cycle_fields_together",
                violation_error_message=(
                    "El código del proceso y ambas fechas van juntos, y solo en un cronograma."
                ),
            ),
            models.CheckConstraint(
                condition=Q(registration_opens__isnull=True)
                | Q(registration_opens__lte=models.F("registration_closes")),
                name="ia_fact_opens_before_closes",
                violation_error_message=(
                    "El inicio de inscripciones no puede ser posterior al cierre."
                ),
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def is_public(self) -> bool:
        return self.active and self.approved_at is not None


class AssistantUsage(models.Model):
    """Aggregate Gemini usage for one UTC month, shared by every Gemini model. No visitor data."""

    GEMINI = "gemini"

    month = models.DateField("mes (UTC)", help_text="Primer día del mes en UTC.")
    provider = models.CharField("proveedor", max_length=20, default=GEMINI)
    reserved_usd = models.DecimalField(
        "reservado (USD)", max_digits=12, decimal_places=6, default=0
    )
    spent_usd = models.DecimalField("gastado (USD)", max_digits=12, decimal_places=6, default=0)
    llm_count = models.PositiveIntegerField("respuestas del modelo", default=0)
    faq_count = models.PositiveIntegerField("respuestas de preguntas frecuentes", default=0)
    error_count = models.PositiveIntegerField("errores del proveedor", default=0)
    timeout_count = models.PositiveIntegerField("tiempos de espera agotados", default=0)
    cap_reached_at = models.DateTimeField("tope alcanzado el", null=True, blank=True)
    updated_at = models.DateTimeField("actualizado el", auto_now=True)

    class Meta:
        verbose_name = "uso mensual del asistente"
        verbose_name_plural = "uso mensual del asistente"
        ordering = ["-month"]
        constraints = [
            models.UniqueConstraint(fields=["month", "provider"], name="ia_usage_month_provider"),
            models.CheckConstraint(
                condition=Q(reserved_usd__gte=0) & Q(spent_usd__gte=0),
                name="ia_usage_amounts_not_negative",
            ),
        ]

    def __str__(self):
        return f"{self.provider} {self.month:%Y-%m}"


class ModelVersion(models.Model):
    """One trained, published prediction model (feature 002, R2).

    `card` is the whole `GET /ia/model/` document. Rows are inserted once by
    `ia.services.publish_model`; afterwards only `is_active` changes. At most one row is active.
    """

    version = models.CharField("versión", max_length=13, unique=True)
    trained_at = models.DateTimeField("entrenado el")
    card = models.JSONField("ficha del modelo")
    is_active = models.BooleanField("activo", default=False)
    created_at = models.DateTimeField("creado el", auto_now_add=True)

    class Meta:
        verbose_name = "versión del modelo"
        verbose_name_plural = "versiones del modelo"
        ordering = ["-trained_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_active"], condition=Q(is_active=True), name="one_active_model"
            ),
        ]

    def __str__(self):
        return self.version
