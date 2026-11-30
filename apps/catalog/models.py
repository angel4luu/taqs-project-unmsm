from django.db import models

from apps.core.models import TimeStampedModel

# The public form sends this instead of a program ("Por definir"), so no program may use it.
RESERVED_PROGRAM_CODE = "orientacion"


class Degree(models.TextChoices):
    MAESTRIA = "maestria", "Maestría"
    DOCTORADO = "doctorado", "Doctorado"
    DIPLOMADO = "diplomado", "Diplomado"


class Program(TimeStampedModel):
    code = models.SlugField("código", max_length=20, unique=True)
    name = models.CharField("nombre", max_length=200)
    short_name = models.CharField("nombre corto", max_length=80)
    degree = models.CharField("grado", max_length=10, choices=Degree.choices)
    area = models.CharField("área", max_length=50)
    description = models.TextField("descripción")
    brochure_url = models.URLField("enlace del brochure", blank=True)
    active = models.BooleanField(
        "activo",
        default=True,
        help_text="Los programas inactivos no aceptan nuevos registros.",
    )

    class Meta:
        verbose_name = "programa"
        verbose_name_plural = "programas"
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(code=RESERVED_PROGRAM_CODE),
                name="catalog_program_code_not_reserved",
                violation_error_message="El código «orientacion» está reservado.",
            ),
        ]

    def __str__(self):
        return self.name


class AdmissionCycle(TimeStampedModel):
    code = models.CharField("código", max_length=10, unique=True)
    registration_opens = models.DateField("inicio de inscripciones")
    registration_closes = models.DateField("cierre de inscripciones")
    is_current = models.BooleanField("proceso actual", default=False)

    class Meta:
        verbose_name = "proceso de admisión"
        verbose_name_plural = "procesos de admisión"
        ordering = ["-registration_opens"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_current"],
                condition=models.Q(is_current=True),
                name="catalog_cycle_single_current",
                violation_error_message="Ya hay un proceso de admisión actual.",
            ),
            models.CheckConstraint(
                condition=models.Q(registration_opens__lte=models.F("registration_closes")),
                name="catalog_cycle_opens_before_closes",
                violation_error_message=(
                    "El inicio de inscripciones no puede ser posterior al cierre."
                ),
            ),
        ]

    def __str__(self):
        return self.code
