"""The 7 programs of the site and the current admission cycle (R17).

Program texts are copied from the frontend's `src/lib/domain/catalogos.ts`, and the cycle's
registration dates from `src/lib/ia/asistente.ts` (repo SebastianAyala201/posgrado-fisi-crm).
"""

import datetime

from django.db import migrations

# (code, degree, area, name, short name, description)
PROGRAMS = [
    (
        "mgti",
        "maestria",
        "Gestión",
        "Maestría en Gestión de Tecnología de la Información",
        "Gestión de TI",
        "Gobierno, estrategia y gestión de servicios de TI para organizaciones públicas y "
        "privadas.",
    ),
    (
        "msw",
        "maestria",
        "Software",
        "Maestría en Ingeniería de Software",
        "Ingeniería de Software",
        "Arquitectura, calidad y procesos para construir software a escala.",
    ),
    (
        "mia",
        "maestria",
        "IA",
        "Maestría en Inteligencia Artificial",
        "Inteligencia Artificial",
        "Aprendizaje automático, aprendizaje profundo y aplicaciones de la IA.",
    ),
    (
        "madi",
        "maestria",
        "Datos",
        "Maestría en Analítica de Datos e Inteligencia Artificial",
        "Analítica de Datos e IA",
        "Ciencia de datos, analítica avanzada y modelos para la toma de decisiones.",
    ),
    (
        "mcs",
        "maestria",
        "Seguridad",
        "Maestría en Ciberseguridad",
        "Ciberseguridad",
        "Protección de la información, gestión de riesgos y respuesta a incidentes.",
    ),
    (
        "dis",
        "doctorado",
        "Investigación",
        "Doctorado en Ingeniería de Sistemas",
        "Doctorado Ing. de Sistemas",
        "Investigación original en ingeniería de sistemas e informática.",
    ),
    (
        "ddt",
        "doctorado",
        "IA",
        "Doctorado en Deep Tech – Tecnologías Profundas con Enfoque en IA",
        "Doctorado Deep Tech",
        "Programa multidisciplinario abierto a profesionales de ciencias e ingeniería.",
    ),
]

CYCLE_CODE = "2027-I"
CYCLE_OPENS = datetime.date(2026, 11, 2)
CYCLE_CLOSES = datetime.date(2027, 2, 26)


def seed(apps, schema_editor):
    Program = apps.get_model("catalog", "Program")
    AdmissionCycle = apps.get_model("catalog", "AdmissionCycle")

    for code, degree, area, name, short_name, description in PROGRAMS:
        Program.objects.get_or_create(
            code=code,
            defaults={
                "degree": degree,
                "area": area,
                "name": name,
                "short_name": short_name,
                "description": description,
            },
        )

    has_current = AdmissionCycle.objects.filter(is_current=True).exists()
    AdmissionCycle.objects.get_or_create(
        code=CYCLE_CODE,
        defaults={
            "registration_opens": CYCLE_OPENS,
            "registration_closes": CYCLE_CLOSES,
            "is_current": not has_current,
        },
    )


def unseed(apps, schema_editor):
    """Fails (PROTECT) if leads already reference the seeded rows."""
    Program = apps.get_model("catalog", "Program")
    AdmissionCycle = apps.get_model("catalog", "AdmissionCycle")

    Program.objects.filter(code__in=[program[0] for program in PROGRAMS]).delete()
    AdmissionCycle.objects.filter(code=CYCLE_CODE).delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
