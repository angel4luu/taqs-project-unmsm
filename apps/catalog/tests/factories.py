import datetime

import factory

from apps.catalog.models import AdmissionCycle, Degree, Program


class ProgramFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Program

    code = factory.Sequence(lambda n: f"prog{n}")
    name = factory.Sequence(lambda n: f"Maestría de prueba {n}")
    short_name = factory.Sequence(lambda n: f"Prueba {n}")
    degree = Degree.MAESTRIA
    area = "Pruebas"
    description = "Programa de prueba."


class AdmissionCycleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = AdmissionCycle

    code = factory.Sequence(lambda n: f"T-{n}")
    registration_opens = datetime.date(2026, 5, 1)
    registration_closes = datetime.date(2026, 8, 31)
    is_current = False
