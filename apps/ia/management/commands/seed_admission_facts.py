"""Seed initially unapproved admission facts from official UNMSM pages (T028).

The Director reviews and approves them in /gestion/ before the assistant uses them. Topics the
official pages do not answer (current registration dates for the catalog cycle, exact fees,
class schedules) are deliberately not seeded, so the assistant admits the gap.
"""

import datetime

from django.core.management.base import BaseCommand

from apps.ia.models import Topic
from apps.ia.services import seed_admission_facts

CHECKED = datetime.date(2026, 11, 30)
PROGRAMS_PAGE = (
    "https://posgrado.unmsm.edu.pe/programas/areas/ingenieria",
    "Programas de Posgrado: Ingenierías",
)
REQUIREMENTS_PAGE = (
    "https://posgrado.unmsm.edu.pe/index.php/admision/requisitos",
    "Requisitos para postular a un posgrado",
)
GUIDE_PAGE = ("https://posgrado.unmsm.edu.pe/index.php/admision/guia", "Guía de admisión")


def fact(topic, title, body, source):
    url, source_title = source
    return {
        "topic": topic,
        "title": title,
        "body": body,
        "source_url": url,
        "source_title": source_title,
        "source_checked_at": CHECKED,
    }


FACTS = [
    fact(
        Topic.REQUIREMENTS,
        "Requisitos para maestría",
        "Para maestría se pide resumen de hoja de vida documentado y foliado, constancia "
        "SUNEDU del grado de Bachiller, copia del documento de identidad y recibo de pago. La "
        "Unidad de Posgrado puede pedir documentos adicionales según el programa.",
        REQUIREMENTS_PAGE,
    ),
    fact(
        Topic.REQUIREMENTS,
        "Requisitos para doctorado",
        "Para doctorado se pide resumen de hoja de vida, constancia SUNEDU del grado de "
        "Maestro o Doctor, documento de identidad, certificado o constancia de idioma, recibo "
        "de pago y proyecto de investigación. La Unidad de Posgrado puede pedir documentos "
        "adicionales.",
        REQUIREMENTS_PAGE,
    ),
    fact(
        Topic.MODALITY,
        "Modalidad de los programas FISI",
        "Las cinco maestrías de la FISI y el Doctorado en Deep Tech se dictan en modalidad "
        "semipresencial; el Doctorado en Ingeniería de Sistemas e Informática es presencial. "
        "Los horarios de clase no están publicados en esta página.",
        PROGRAMS_PAGE,
    ),
    fact(
        Topic.COST_POLICY,
        "Pago de inscripción",
        "El pago de inscripción se hace mediante SanMarket-UNMSM y se completa por BCP o Yape. "
        "La página no publica el monto de inscripción ni el costo del programa.",
        GUIDE_PAGE,
    ),
    fact(
        Topic.ADMISSION_STEPS,
        "Pasos de admisión",
        "La guía oficial organiza la postulación en ocho pasos: consultar el cronograma, "
        "verificar vacantes, revisar requisitos, pagar la inscripción, inscribirse por "
        "internet, enviar el expediente, rendir la evaluación y consultar los resultados.",
        GUIDE_PAGE,
    ),
]


class Command(BaseCommand):
    help = "Crea los datos de admisión oficiales (sin aprobar) que aún no existen."

    def handle(self, *args, **options):
        created = seed_admission_facts(FACTS)
        self.stdout.write(
            f"{created} dato(s) de admisión creado(s), pendientes de aprobación en /gestion/."
        )
