"""Test data. All names and contacts are invented."""

import factory
from django.utils import timezone

from apps.catalog.models import AdmissionCycle
from apps.catalog.tests.factories import AdmissionCycleFactory, ProgramFactory
from apps.leads.domain import Channel, ConsentSource, CreatedVia, NoteKind, Stage
from apps.leads.models import FollowUpNote, Lead, Prospect, StageTransition

PUBLIC_ID_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def _public_id(number: int) -> str:
    characters = []
    for _ in range(6):
        number, index = divmod(number, len(PUBLIC_ID_ALPHABET))
        characters.append(PUBLIC_ID_ALPHABET[index])
    return "PG-" + "".join(reversed(characters))


def _current_cycle() -> AdmissionCycle:
    current = AdmissionCycle.objects.filter(is_current=True).first()
    return current or AdmissionCycleFactory(is_current=True)


class ProspectFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Prospect

    first_name = "Ana"
    last_name = "Prueba"
    email_normalized = factory.Sequence(lambda n: f"prospect{n}@example.test")
    phone_e164 = factory.Sequence(lambda n: f"+519{n:08d}")
    consent_at = factory.LazyFunction(timezone.now)
    consent_text_version = "v1-2026-11"
    consent_source = ConsentSource.WEB_FORM


class LeadFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Lead

    public_id = factory.Sequence(_public_id)
    prospect = factory.SubFactory(ProspectFactory)
    program = factory.SubFactory(ProgramFactory)
    cycle = factory.LazyFunction(_current_cycle)
    channel = Channel.WEB
    created_via = CreatedVia.WEB_FORM
    last_activity_at = factory.LazyFunction(timezone.now)


class StageTransitionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = StageTransition

    lead = factory.SubFactory(LeadFactory)
    to_stage = Stage.NEW
    actor_label = "Formulario web"


class FollowUpNoteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FollowUpNote

    lead = factory.SubFactory(LeadFactory)
    kind = NoteKind.NOTE
    body = "Nota de prueba."
    author_label = "Personal de prueba"
