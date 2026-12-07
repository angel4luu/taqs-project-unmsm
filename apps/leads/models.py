"""Prospects, leads and their append-only history (data-model.md).

Business rules live in `services.py`; the models only declare data and database constraints.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel
from apps.leads.domain import (
    Channel,
    ConsentSource,
    ContactMethod,
    CreatedVia,
    LossReason,
    NoteKind,
    Stage,
)


class Prospect(TimeStampedModel):
    """One real person, deduplicated by normalized email and phone."""

    first_name = models.CharField("nombres", max_length=100)
    last_name = models.CharField("apellidos", max_length=100)
    # Null rather than blank, so that the unique constraints ignore missing values.
    email_normalized = models.CharField("correo", max_length=254, null=True, blank=True)  # noqa: DJ001
    phone_e164 = models.CharField("celular", max_length=16, null=True, blank=True)  # noqa: DJ001
    consent_at = models.DateTimeField("consentimiento otorgado el")
    consent_text_version = models.CharField("versión del texto de consentimiento", max_length=20)
    consent_source = models.CharField(
        "origen del consentimiento", max_length=10, choices=ConsentSource.choices
    )
    promo_opt_in = models.BooleanField("acepta promociones", default=False)
    anonymized_at = models.DateTimeField("anonimizado el", null=True, blank=True)

    class Meta:
        verbose_name = "interesado"
        verbose_name_plural = "interesados"
        constraints = [
            models.CheckConstraint(
                condition=Q(email_normalized__isnull=False) | Q(phone_e164__isnull=False),
                name="leads_prospect_has_contact",
            ),
            models.UniqueConstraint(
                fields=["email_normalized"],
                condition=Q(email_normalized__isnull=False),
                name="leads_prospect_email_unique",
            ),
            models.UniqueConstraint(
                fields=["phone_e164"],
                condition=Q(phone_e164__isnull=False),
                name="leads_prospect_phone_unique",
            ),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Lead(TimeStampedModel):
    """A prospect's interest in one program in one cycle. The funnel stage lives here."""

    public_id = models.CharField("código", max_length=9, unique=True)
    prospect = models.ForeignKey(
        Prospect, on_delete=models.PROTECT, related_name="leads", verbose_name="interesado"
    )
    program = models.ForeignKey(
        "catalog.Program",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="leads",
        verbose_name="programa",
        help_text="Vacío significa «Por definir».",
    )
    cycle = models.ForeignKey(
        "catalog.AdmissionCycle",
        on_delete=models.PROTECT,
        related_name="leads",
        verbose_name="proceso de admisión",
    )
    # Changed only by `leads.services.change_stage()`.
    stage = models.CharField("etapa", max_length=12, choices=Stage.choices, default=Stage.NEW)
    loss_reason = models.CharField(  # noqa: DJ001
        "motivo de no conversión",
        max_length=20,
        choices=LossReason.choices,
        null=True,
        blank=True,
    )
    channel = models.CharField("canal de captación", max_length=10, choices=Channel.choices)
    channel_detail = models.CharField("detalle del canal", max_length=200, blank=True)
    utm_source = models.CharField("UTM source", max_length=100, blank=True)
    utm_medium = models.CharField("UTM medium", max_length=100, blank=True)
    utm_campaign = models.CharField("UTM campaign", max_length=100, blank=True)
    preferred_contact = models.CharField(
        "medio de contacto preferido",
        max_length=10,
        choices=ContactMethod.choices,
        default=ContactMethod.WHATSAPP,
    )
    message = models.TextField("mensaje", max_length=500, blank=True)
    created_via = models.CharField("registrado vía", max_length=10, choices=CreatedVia.choices)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="created_leads",
        verbose_name="registrado por",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assigned_leads",
        verbose_name="asignado a",
    )
    first_contacted_at = models.DateTimeField("primer contacto", null=True, blank=True)
    last_activity_at = models.DateTimeField("última actividad")
    follow_up_at = models.DateTimeField("próximo seguimiento", null=True, blank=True)
    possible_duplicate = models.BooleanField("posible duplicado", default=False)
    confirmation_sent_at = models.DateTimeField("confirmación enviada el", null=True, blank=True)
    confirmation_requested_at = models.DateTimeField(
        "confirmación solicitada el", null=True, blank=True
    )

    class Meta:
        verbose_name = "interés"
        verbose_name_plural = "intereses"
        constraints = [
            # One open lead per prospect, program and cycle. "Por definir" (null program)
            # counts as a value of its own.
            models.UniqueConstraint(
                fields=["prospect", "program", "cycle"],
                condition=~Q(stage__in=[Stage.ADMITTED, Stage.LOST]),
                nulls_distinct=False,
                name="leads_lead_one_open",
            ),
            models.CheckConstraint(
                condition=(
                    Q(stage=Stage.LOST, loss_reason__isnull=False)
                    | (~Q(stage=Stage.LOST) & Q(loss_reason__isnull=True))
                ),
                name="leads_lead_loss_reason_iff_lost",
            ),
        ]
        indexes = [models.Index(fields=["cycle", "created_at"], name="leads_lead_cycle_created")]

    def __str__(self):
        return self.public_id


class AppendOnlyModel(TimeStampedModel):
    """History rows are inserted once: never updated, never deleted."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError(f"{type(self).__name__} is append-only and cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError(f"{type(self).__name__} is append-only and cannot be deleted.")


class StageTransition(AppendOnlyModel):
    lead = models.ForeignKey(
        Lead, on_delete=models.PROTECT, related_name="transitions", verbose_name="interés"
    )
    # Null only for the creation entry.
    from_stage = models.CharField(  # noqa: DJ001
        "etapa anterior", max_length=12, choices=Stage.choices, null=True, blank=True
    )
    to_stage = models.CharField("etapa nueva", max_length=12, choices=Stage.choices)
    loss_reason = models.CharField(  # noqa: DJ001
        "motivo de no conversión",
        max_length=20,
        choices=LossReason.choices,
        null=True,
        blank=True,
    )
    # Null means a system action.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stage_transitions",
        verbose_name="usuario",
    )
    # Snapshot of the name, so history does not change if a user is renamed.
    actor_label = models.CharField("autor", max_length=100)
    is_correction = models.BooleanField("es corrección", default=False)

    class Meta:
        verbose_name = "cambio de etapa"
        verbose_name_plural = "cambios de etapa"

    def __str__(self):
        return f"{self.from_stage or '—'} → {self.to_stage}"


class FollowUpNote(AppendOnlyModel):
    lead = models.ForeignKey(
        Lead, on_delete=models.PROTECT, related_name="notes", verbose_name="interés"
    )
    kind = models.CharField("tipo", max_length=10, choices=NoteKind.choices)
    is_system = models.BooleanField("automática", default=False)
    body = models.TextField("texto", max_length=2000)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="follow_up_notes",
        verbose_name="usuario",
    )
    author_label = models.CharField("autor", max_length=100)

    class Meta:
        verbose_name = "nota de seguimiento"
        verbose_name_plural = "notas de seguimiento"

    def __str__(self):
        # Never the body: it can contain personal data.
        return f"{self.get_kind_display()} de {self.author_label}"
